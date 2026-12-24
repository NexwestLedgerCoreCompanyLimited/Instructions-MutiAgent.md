#!/usr/bin/env python3
"""Run one command with preflight, timeout, digest, proof, and anti-loop state."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


EXIT_OK = 0
EXIT_USAGE = 4
EXIT_ANTI_LOOP = 75
EXIT_TIMEOUT = 124
EXIT_CANNOT_EXECUTE = 126
EXIT_MISSING = 127
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
ERROR_LINE = re.compile(
    r"(?i)(\berror\b|\bfailed\b|\bfailure\b|exception|traceback|\bpanic\b|"
    r"\bfatal\b|undefined reference|segmentation fault|assertion(?:error)?|"
    r"\bexpected\b.*\bgot\b|compilation terminated)"
)
LOCKFILE_MANAGERS = (
    ("pnpm-lock.yaml", "pnpm"),
    ("package-lock.json", "npm"),
    ("yarn.lock", "yarn"),
    ("bun.lock", "bun"),
    ("bun.lockb", "bun"),
    ("uv.lock", "uv"),
    ("poetry.lock", "poetry"),
    ("Pipfile.lock", "pipenv"),
    ("requirements.txt", "pip"),
    ("Cargo.lock", "cargo"),
    ("go.sum", "go"),
    ("Gemfile.lock", "bundler"),
    ("composer.lock", "composer"),
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": 1, "runs": {}}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": 1, "runs": {}}
    if not isinstance(value, dict):
        return {"version": 1, "runs": {}}
    value.setdefault("version", 1)
    value.setdefault("runs", {})
    return value


def _write_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _update_anti_loop(
    path: Path, cwd: Path, fingerprint: str, command_exit: int
) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + ".lock")
    with lock_path.open("a+b") as lock:
        lock.seek(0, os.SEEK_END)
        if lock.tell() == 0:
            lock.write(b"\0")
            lock.flush()
        lock.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            unlock = lambda: msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            unlock = lambda: fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        try:
            state = _load_state(path)
            runs = state["runs"]
            key = str(cwd.resolve())
            if command_exit == 0:
                runs.pop(key, None)
                status = "PASS"
                streak = 0
            else:
                previous = runs.get(key, {})
                streak = (
                    int(previous.get("streak", 0)) + 1
                    if previous.get("fingerprint") == fingerprint
                    else 1
                )
                status = "STOP_AND_DIAGNOSE" if streak >= 2 else "FIRST_FAILURE"
                runs[key] = {
                    "fingerprint": fingerprint,
                    "streak": streak,
                    "exit_code": command_exit,
                    "at": _now(),
                }
            _write_state(path, state)
            return {"status": status, "streak": streak}
        finally:
            unlock()


def _safe_command(command: list[str]) -> str:
    safe: list[str] = []
    redact_next = False
    sensitive = re.compile(r"(?i)(token|password|passwd|secret|api[-_]?key|authorization)")
    for argument in command:
        if redact_next:
            safe.append("<redacted>")
            redact_next = False
            continue
        if argument.startswith("-") and sensitive.search(argument):
            if "=" in argument:
                flag, _, _value = argument.partition("=")
                safe.append(f"{flag}=<redacted>")
            else:
                safe.append(argument)
                redact_next = True
            continue
        assignment = re.match(r"(?i)^([A-Z0-9_]*(?:TOKEN|PASSWORD|SECRET|KEY))=.*$", argument)
        safe.append(f"{assignment.group(1)}=<redacted>" if assignment else argument)
    return shlex.join(safe)


def _preflight(command: list[str], required: list[str], cwd: Path) -> dict[str, Any]:
    missing = [binary for binary in required if not shutil.which(binary)]
    executable = command[0]
    if os.sep in executable or (os.altsep and os.altsep in executable):
        executable_path = Path(executable)
        if not executable_path.is_absolute():
            executable_path = cwd / executable_path
        if not executable_path.exists() or not os.access(executable_path, os.X_OK):
            missing.append(executable)
    elif not shutil.which(executable):
        missing.append(executable)

    lockfile = None
    package_manager = None
    for filename, manager in LOCKFILE_MANAGERS:
        if (cwd / filename).exists():
            lockfile = filename
            package_manager = manager
            break
    if package_manager is None and (cwd / "pyproject.toml").exists():
        lockfile = "pyproject.toml"
        package_manager = "python"
    if package_manager is None and (cwd / "package.json").exists():
        lockfile = "package.json"
        package_manager = "node"

    env_path = cwd / ".env"
    env_keys: list[str] = []
    if env_path.is_file():
        try:
            for line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
                match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
                if match and match.group(1) not in env_keys:
                    env_keys.append(match.group(1))
                if len(env_keys) >= 50:
                    break
        except OSError as exc:
            print(f"WARNING cannot inspect .env keys: {exc}", file=sys.stderr)
    return {
        "cwd": str(cwd.resolve()),
        "runner": command[0],
        "package_manager": package_manager or "none-detected",
        "lockfile": lockfile or "none",
        "required": required,
        "missing": sorted(set(missing)),
        "env_file_present": env_path.is_file(),
        "env_keys_present": sorted(env_keys),
        "python": sys.version.split()[0],
    }


def _terminate(process: subprocess.Popen[bytes]) -> str:
    if process.poll() is not None:
        return "already-exited"
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            check=False,
        )
        return "taskkill"
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return "already-exited"
    try:
        process.wait(timeout=2)
        return "SIGTERM"
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=2)
        return "SIGTERM+SIGKILL"


def _read_bounded(handle: Any, max_bytes: int) -> bytes:
    handle.flush()
    handle.seek(0, os.SEEK_END)
    size = handle.tell()
    handle.seek(0)
    if size <= max_bytes:
        return handle.read(size)
    head_size = min(65536, max_bytes // 4)
    head = handle.read(head_size)
    handle.seek(max(head_size, size - (max_bytes - head_size)))
    tail = handle.read(max_bytes - head_size)
    return head + b"\n...<middle truncated>...\n" + tail


def _run(command: list[str], cwd: Path, timeout: float, max_bytes: int) -> dict[str, Any]:
    started = time.monotonic()
    timed_out = False
    termination = None
    with tempfile.TemporaryFile() as output:
        kwargs: dict[str, Any] = {
            "cwd": str(cwd),
            "stdin": subprocess.DEVNULL,
            "stdout": output,
            "stderr": subprocess.STDOUT,
        }
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        process = subprocess.Popen(command, **kwargs)
        try:
            exit_code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            termination = _terminate(process)
            exit_code = EXIT_TIMEOUT
        text = _read_bounded(output, max_bytes).decode("utf-8", errors="replace")
    return {
        "exit_code": exit_code,
        "timed_out": timed_out,
        "termination": termination,
        "duration_s": round(time.monotonic() - started, 3),
        "output": text,
    }


def _signature(output: str) -> tuple[str, str]:
    clean = ANSI.sub("", output)
    lines = clean.splitlines()
    selected: list[str] = []
    index = 0
    while index < len(lines) and len(selected) < 16:
        line = lines[index]
        if ERROR_LINE.search(line):
            selected.append(line.strip())
            for following in lines[index + 1 : index + 4]:
                if following.strip():
                    selected.append(following.strip())
            index += 3
        index += 1
    if not selected:
        selected = [line.strip() for line in lines if line.strip()][-20:]
    digest = hashlib.sha256("\n".join(selected).encode("utf-8")).hexdigest()[:16]
    return digest, "\n".join(selected[:16]) or "(no output)"


def _tail(output: str, max_lines: int, max_bytes: int) -> str:
    lines = output.splitlines()
    selected = "\n".join(lines[-max_lines:])
    encoded = selected.encode("utf-8")
    if len(encoded) > max_bytes:
        selected = encoded[-max_bytes:].decode("utf-8", errors="replace")
    return selected or "(no output)"


def _git_diff_stat(cwd: Path) -> str:
    if not shutil.which("git"):
        return "NOT RUN (git unavailable)"
    root = subprocess.run(
        ["git", "-C", str(cwd), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    if root.returncode != 0:
        return "not a git repository"
    sections = []
    for label, extra in (("unstaged", []), ("staged", ["--cached"])):
        result = subprocess.run(
            ["git", "-C", str(cwd), "diff", *extra, "--stat"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        body = result.stdout.strip() or "(no tracked changes)"
        if result.returncode:
            body = f"git diff failed ({result.returncode}): {result.stderr.strip()}"
        sections.append(f"{label}:\n{body}")
    return "\n".join(sections)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cwd", default=".")
    parser.add_argument("--verify", action="store_true", help="mark this project test run for the completion hook")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--require", action="append", default=[])
    parser.add_argument(
        "--state",
        default=os.environ.get(
            "RUN_CHECKED_STATE", ".agent-guardrails/exec_state.json"
        ),
    )
    parser.add_argument("--tail-lines", type=int, default=80)
    parser.add_argument("--max-output-bytes", type=int, default=65536)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        print("ERROR a command is required after --", file=sys.stderr)
        return EXIT_USAGE
    if not math.isfinite(args.timeout) or args.timeout <= 0 or args.tail_lines <= 0 or args.max_output_bytes <= 0:
        print("ERROR timeout and output limits must be positive", file=sys.stderr)
        return EXIT_USAGE
    cwd = Path(args.cwd).expanduser().resolve()
    if not cwd.is_dir():
        print(f"ERROR working directory does not exist: {cwd}", file=sys.stderr)
        return EXIT_USAGE

    preflight = _preflight(command, args.require, cwd)
    lines = [
        "PREFLIGHT",
        *(f"{key}={json.dumps(value, ensure_ascii=False)}" for key, value in preflight.items()),
        f"COMMAND\n{_safe_command(command)}",
    ]
    if preflight["missing"]:
        lines.extend(
            [
                "RESULT",
                "exit_code=127",
                "status=MISSING_BINARY",
                "DIGEST",
                f"missing required executable(s): {', '.join(preflight['missing'])}",
            ]
        )
        print("\n".join(lines))
        return EXIT_MISSING

    try:
        result = _run(command, cwd, args.timeout, args.max_output_bytes)
    except FileNotFoundError:
        print("\n".join([*lines, "RESULT", "exit_code=127", "status=COMMAND_NOT_FOUND"]))
        return EXIT_MISSING
    except PermissionError:
        print("\n".join([*lines, "RESULT", "exit_code=126", "status=NOT_EXECUTABLE"]))
        return EXIT_CANNOT_EXECUTE

    error_hash, root_cause = _signature(result["output"])
    fingerprint = hashlib.sha256(
        json.dumps({"command": command, "error_hash": error_hash}).encode("utf-8")
    ).hexdigest()[:16]
    loop = _update_anti_loop(
        Path(args.state).expanduser().resolve(),
        cwd,
        fingerprint,
        result["exit_code"],
    )
    diff_stat = _git_diff_stat(cwd)
    lines.extend(
        [
            "RESULT",
            f"command_exit_code={result['exit_code']}",
            *([f"verification={loop['status']}"] if args.verify else []),
            f"wrapper_exit_code={EXIT_ANTI_LOOP if loop['status'] == 'STOP_AND_DIAGNOSE' else result['exit_code']}",
            f"timed_out={str(result['timed_out']).lower()}",
            f"termination={result['termination'] or 'none'}",
            f"duration_s={result['duration_s']}",
            f"error_hash={error_hash}",
            "ANTI_LOOP",
            f"status={loop['status']}",
            f"streak={loop['streak']}",
            "DIGEST",
            root_cause,
            f"RAW_TAIL (last {args.tail_lines} lines, 16384-byte cap)",
            _tail(result["output"], args.tail_lines, 16384),
            "GIT_DIFF_STAT",
            diff_stat,
        ]
    )
    print("\n".join(lines))
    return EXIT_ANTI_LOOP if loop["status"] == "STOP_AND_DIAGNOSE" else result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
