#!/usr/bin/env python3
"""Track, readiness-check, and clean up long-running process groups."""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


EXIT_OK = 0
EXIT_CONFLICT = 2
EXIT_MISSING = 3
EXIT_USAGE = 4


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _emit(value: dict[str, Any]) -> None:
    print(json.dumps(value, ensure_ascii=False, sort_keys=True))


def _error(message: str, code: int, **extra: Any) -> int:
    _emit({"status": "error", "message": message, "exit_code": code, **extra})
    return code


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": 1, "processes": {}, "history": []}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"cannot read state {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"state {path} must contain a JSON object")
    value.setdefault("version", 1)
    value.setdefault("processes", {})
    value.setdefault("history", [])
    return value


def _write_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


@contextlib.contextmanager
def _locked_state(path: Path) -> Iterator[dict[str, Any]]:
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
            yield state
            _write_state(path, state)
        finally:
            unlock()


def _pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _group_alive(pgid: int | None) -> bool:
    if not pgid or pgid <= 0 or os.name == "nt":
        return False
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _entry_running(entry: dict[str, Any]) -> bool:
    return _pid_alive(entry.get("pid")) or _group_alive(entry.get("pgid"))


def _record_history(state: dict[str, Any], entry: dict[str, Any], outcome: str) -> None:
    record = dict(entry)
    record["outcome"] = outcome
    record["recorded_at"] = _now()
    state.setdefault("history", []).append(record)
    del state["history"][:-20]


def _spawn(command: list[str], cwd: Path, log_path: Path) -> subprocess.Popen[bytes]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log = log_path.open("ab", buffering=0)
    kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "stdin": subprocess.DEVNULL,
        "stdout": log,
        "stderr": subprocess.STDOUT,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    try:
        return subprocess.Popen(command, **kwargs)
    finally:
        log.close()


def _terminate_group(entry: dict[str, Any], timeout: float) -> dict[str, Any]:
    pid = int(entry.get("pid") or 0)
    pgid = int(entry.get("pgid") or 0)
    if os.name == "nt":
        if not _pid_alive(pid):
            return {"terminated": False, "reason": "already exited"}
        result = subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
            timeout=max(1.0, timeout),
            check=False,
        )
        return {
            "terminated": result.returncode == 0,
            "method": "taskkill",
            "exit_code": result.returncode,
        }

    if pid <= 1 or pgid != pid or pgid == os.getpgrp():
        raise RuntimeError("refusing to signal an invalid or unrelated process group")
    if not _group_alive(pgid):
        return {"terminated": False, "reason": "already exited"}
    os.killpg(pgid, signal.SIGTERM)
    deadline = time.monotonic() + max(0.1, timeout)
    while _group_alive(pgid) and time.monotonic() < deadline:
        time.sleep(0.05)
    method = "SIGTERM"
    if _group_alive(pgid):
        os.killpg(pgid, signal.SIGKILL)
        method = "SIGTERM+SIGKILL"
        kill_deadline = time.monotonic() + 1.0
        while _group_alive(pgid) and time.monotonic() < kill_deadline:
            time.sleep(0.05)
    return {"terminated": True, "method": method}


def _tail_text(path: Path, max_bytes: int = 8192, max_lines: int = 50) -> str:
    if not path.exists():
        return ""
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        handle.seek(max(0, size - max_bytes))
        data = handle.read(max_bytes)
    text = data.decode("utf-8", errors="replace")
    return "\n".join(text.splitlines()[-max_lines:])


def _tcp_ready(host: str, port: int, timeout: float) -> bool:
    try:
        with socket.create_connection((host, port), timeout=max(0.05, timeout)):
            return True
    except OSError:
        return False


def _http_ready(url: str, timeout: float) -> bool:
    request = urllib.request.Request(url, headers={"User-Agent": "agent-guardrails/1"})
    try:
        with urllib.request.urlopen(request, timeout=max(0.05, timeout)) as response:
            return 200 <= response.status < 400
    except urllib.error.HTTPError as exc:
        return exc.code < 500
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def _parse_tcp(value: str) -> tuple[str, int]:
    if value.startswith("["):
        host, separator, port_text = value[1:].partition("]:")
    else:
        host, separator, port_text = value.rpartition(":")
    if not separator or not host:
        raise ValueError("TCP target must be HOST:PORT")
    port = int(port_text)
    if not 1 <= port <= 65535:
        raise ValueError("TCP port must be between 1 and 65535")
    return host, port


def _port_owners(port: int) -> list[dict[str, Any]]:
    owners: list[dict[str, Any]] = []
    if shutil.which("lsof"):
        result = subprocess.run(
            ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fpc"],
            capture_output=True,
            text=True,
            check=False,
        )
        current: dict[str, Any] = {}
        for line in result.stdout.splitlines():
            if line.startswith("p"):
                if current:
                    owners.append(current)
                current = {"pid": int(line[1:]) if line[1:].isdigit() else None}
            elif line.startswith("c") and current:
                current["command"] = line[1:]
        if current:
            owners.append(current)
    elif shutil.which("ss"):
        result = subprocess.run(
            ["ss", "-ltnp"], capture_output=True, text=True, check=False
        )
        for line in result.stdout.splitlines():
            if f":{port} " not in line:
                continue
            match = re.search(r'users:\(\("([^"]+)",pid=(\d+)', line)
            if match:
                owners.append({"command": match.group(1), "pid": int(match.group(2))})
    elif shutil.which("netstat"):
        result = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True, check=False
        )
        for line in result.stdout.splitlines():
            fields = line.split()
            if len(fields) >= 5 and f":{port}" in fields[1] and "LISTEN" in line.upper():
                pid_text = fields[-1]
                owners.append({"pid": int(pid_text) if pid_text.isdigit() else None})
    return owners


def _port_occupied(port: int) -> bool:
    if _port_owners(port):
        return True
    for host in ("127.0.0.1", "::1"):
        try:
            with socket.create_connection((host, port), timeout=0.1):
                return True
        except OSError:
            continue
    return False


def _get_entry(path: Path, name: str) -> dict[str, Any] | None:
    return _load_state(path).get("processes", {}).get(name)


def _cmd_start(args: argparse.Namespace, state_path: Path) -> int:
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        return _error("a command is required after --", EXIT_USAGE)
    cwd = Path(args.cwd).expanduser().resolve()
    if not cwd.is_dir():
        return _error(f"working directory does not exist: {cwd}", EXIT_USAGE)
    if args.port is not None and not 1 <= args.port <= 65535:
        return _error("port must be between 1 and 65535", EXIT_USAGE)
    if args.port is not None and _port_occupied(args.port):
        return _error(
            "port is already occupied",
            EXIT_CONFLICT,
            port=args.port,
            owners=_port_owners(args.port),
        )

    result: dict[str, Any]
    code = EXIT_OK
    with _locked_state(state_path) as state:
        processes = state["processes"]
        previous = processes.get(args.name)
        replaced_stale = False
        if previous and _entry_running(previous):
            return _error(
                "a live process with this name already exists",
                EXIT_CONFLICT,
                name=args.name,
                pid=previous.get("pid"),
            )
        if previous:
            _record_history(state, previous, "replaced-stale")
            del processes[args.name]
            replaced_stale = True

        log_path = (
            Path(args.log).expanduser().resolve()
            if args.log
            else state_path.parent / "logs" / f"{args.name}.log"
        )
        child = _spawn(command, cwd, log_path)
        pgid = child.pid if os.name != "nt" else None
        time.sleep(0.15)
        exited = child.poll() is not None
        entry = {
            "name": args.name,
            "pid": child.pid,
            "pgid": pgid,
            "command": command,
            "cwd": str(cwd),
            "port": args.port,
            "log": str(log_path),
            "started_at": _now(),
            "status": "exited" if exited else "running",
        }
        if exited:
            entry["exit_code"] = child.returncode
            code = EXIT_CONFLICT
        processes[args.name] = entry
        result = {
            "status": entry["status"],
            "name": args.name,
            "pid": child.pid,
            "pgid": entry["pgid"],
            "port": args.port,
            "log": str(log_path),
            "replaced_stale": replaced_stale,
        }
        if exited:
            result["exit_code"] = child.returncode
            result["message"] = "command exited before readiness"
    _emit(result)
    return code


def _cmd_status(args: argparse.Namespace, state_path: Path) -> int:
    with _locked_state(state_path) as state:
        processes = state["processes"]
        if args.name and args.name not in processes:
            return _error(f"no process named {args.name}", EXIT_MISSING)
        selected = (
            {args.name: processes[args.name]} if args.name else dict(processes)
        )
        rows = []
        for name, entry in selected.items():
            alive = _entry_running(entry)
            if not alive and entry.get("status") == "running":
                entry["status"] = "stale"
            rows.append({**entry, "alive": alive})
        result = rows[0] if args.name else {"count": len(rows), "processes": rows}
    _emit(result)
    return EXIT_OK


def _cmd_wait_ready(args: argparse.Namespace, state_path: Path) -> int:
    entry = _get_entry(state_path, args.name)
    if not entry:
        return _error(f"no process named {args.name}", EXIT_MISSING)
    if args.timeout <= 0:
        return _error("timeout must be positive", EXIT_USAGE)
    try:
        tcp = _parse_tcp(args.tcp) if args.tcp else None
        pattern = re.compile(args.log_regex) if args.log_regex else None
    except (ValueError, re.error) as exc:
        return _error(str(exc), EXIT_USAGE)

    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        if not _entry_running(entry):
            _emit(
                {
                    "status": "exited",
                    "name": args.name,
                    "exit_code": entry.get("exit_code"),
                }
            )
            return EXIT_CONFLICT
        remaining = max(0.05, min(0.5, deadline - time.monotonic()))
        ready = False
        if args.http:
            ready = _http_ready(args.http, remaining)
        elif tcp:
            ready = _tcp_ready(tcp[0], tcp[1], remaining)
        elif pattern:
            ready = bool(pattern.search(_tail_text(Path(entry["log"]), 65536, 2000)))
        if ready:
            _emit({"status": "ready", "name": args.name, "signal": _signal_name(args)})
            return EXIT_OK
        time.sleep(min(0.1, max(0.0, deadline - time.monotonic())))

    with _locked_state(state_path) as state:
        current = state["processes"].get(args.name)
        if not current or (current["pid"], current["started_at"]) != (entry["pid"], entry["started_at"]):
            return _error("tracked process changed while waiting", EXIT_CONFLICT)
        termination = _terminate_group(current, timeout=2.0)
        current["status"] = "timeout"
        current["ended_at"] = _now()
        current["termination"] = termination
    _emit(
        {
            "status": "timeout",
            "name": args.name,
            "signal": _signal_name(args),
            "termination": termination,
        }
    )
    return EXIT_CONFLICT


def _signal_name(args: argparse.Namespace) -> str:
    if args.http:
        return f"http:{args.http}"
    if args.tcp:
        return f"tcp:{args.tcp}"
    return "log-regex"


def _cmd_tail(args: argparse.Namespace, state_path: Path) -> int:
    entry = _get_entry(state_path, args.name)
    if not entry:
        return _error(f"no process named {args.name}", EXIT_MISSING)
    log_path = Path(entry["log"])
    text = _tail_text(log_path, args.bytes, args.lines)
    print(f"# name={args.name} log={log_path} max_bytes={args.bytes}")
    print(text, end="" if text.endswith("\n") else "\n")
    return EXIT_OK


def _cmd_stop(args: argparse.Namespace, state_path: Path) -> int:
    with _locked_state(state_path) as state:
        entry = state["processes"].get(args.name)
        if not entry:
            return _error(f"no process named {args.name}", EXIT_MISSING)
        termination = _terminate_group(entry, args.timeout)
        del state["processes"][args.name]
        _record_history(state, {**entry, "termination": termination}, "stopped")
    _emit({"status": "stopped", "name": args.name, "termination": termination})
    return EXIT_OK


def _cmd_cleanup(args: argparse.Namespace, state_path: Path) -> int:
    acted: list[dict[str, Any]] = []
    with _locked_state(state_path) as state:
        orphan_names: list[str] = []
        stale_names: list[str] = []
        for name, entry in list(state["processes"].items()):
            pid_alive = _pid_alive(entry.get("pid"))
            group_alive = _group_alive(entry.get("pgid"))
            if group_alive and not pid_alive:
                orphan_names.append(name)
            elif not group_alive and not pid_alive:
                stale_names.append(name)
        if args.yes:
            for name in orphan_names:
                entry = state["processes"][name]
                termination = _terminate_group(entry, args.timeout)
                acted.append({"name": name, "kind": "orphan", **termination})
                _record_history(state, entry, "orphan-cleaned")
                del state["processes"][name]
            for name in stale_names:
                entry = state["processes"][name]
                acted.append({"name": name, "kind": "stale", "removed": True})
                _record_history(state, entry, "stale-removed")
                del state["processes"][name]
    _emit(
        {
            "status": "cleaned" if args.yes else "dry-run",
            "orphans": orphan_names,
            "stale": stale_names,
            "actions": acted,
            "hint": "rerun with --yes to clean" if not args.yes else None,
        }
    )
    return EXIT_OK


def _cmd_port_owner(args: argparse.Namespace) -> int:
    if not 1 <= args.port <= 65535:
        return _error("port must be between 1 and 65535", EXIT_USAGE)
    owners = _port_owners(args.port)
    _emit(
        {
            "port": args.port,
            "occupied": _port_occupied(args.port),
            "owners": owners,
        }
    )
    return EXIT_OK


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state",
        default=os.environ.get(
            "PROC_GUARD_STATE", ".agent-guardrails/processes.json"
        ),
        help="state JSON path (default: %(default)s)",
    )
    sub = parser.add_subparsers(dest="action", required=True)

    start = sub.add_parser("start", help="spawn a tracked process group")
    start.add_argument("--name", required=True)
    start.add_argument("--cwd", default=".")
    start.add_argument("--port", type=int)
    start.add_argument("--log")
    start.add_argument("command", nargs=argparse.REMAINDER)
    start.set_defaults(handler=_cmd_start)

    status = sub.add_parser("status", help="show tracked process state")
    status.add_argument("--name")
    status.set_defaults(handler=_cmd_status)

    ready = sub.add_parser("wait-ready", help="poll a signal until a hard deadline")
    ready.add_argument("--name", required=True)
    ready.add_argument("--timeout", type=float, default=30.0)
    ready.add_argument("--http")
    ready.add_argument("--tcp")
    ready.add_argument("--log-regex")
    ready.set_defaults(handler=_cmd_wait_ready)

    tail = sub.add_parser("tail", help="read a bounded log tail")
    tail.add_argument("--name", required=True)
    tail.add_argument("--lines", type=int, default=50)
    tail.add_argument("--bytes", type=int, default=8192)
    tail.set_defaults(handler=_cmd_tail)

    stop = sub.add_parser("stop", help="gracefully stop a tracked group")
    stop.add_argument("--name", required=True)
    stop.add_argument("--timeout", type=float, default=5.0)
    stop.set_defaults(handler=_cmd_stop)

    cleanup = sub.add_parser("cleanup-orphans", help="report or clean tracked orphans")
    cleanup.add_argument("--yes", action="store_true")
    cleanup.add_argument("--timeout", type=float, default=2.0)
    cleanup.set_defaults(handler=_cmd_cleanup)

    owner = sub.add_parser("port-owner", help="identify a TCP listener")
    owner.add_argument("--port", type=int, required=True)
    owner.set_defaults(handler=_cmd_port_owner)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    state_path = Path(args.state).expanduser().resolve()
    if args.action == "start" and (not args.name.strip() or re.search(r"[/\\\x00-\x1f]", args.name)):
        return _error("name must be a single non-empty path component", EXIT_USAGE)
    if hasattr(args, "timeout") and (not math.isfinite(args.timeout) or args.timeout <= 0):
        return _error("timeout must be finite and positive", EXIT_USAGE)
    if args.action == "wait-ready":
        chosen = [bool(args.http), bool(args.tcp), bool(args.log_regex)]
        if sum(chosen) != 1:
            return _error(
                "choose exactly one of --http, --tcp, or --log-regex", EXIT_USAGE
            )
    try:
        if args.action == "port-owner":
            return args.handler(args)
        return args.handler(args, state_path)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        return _error(str(exc), EXIT_CONFLICT)


if __name__ == "__main__":
    sys.exit(main())
