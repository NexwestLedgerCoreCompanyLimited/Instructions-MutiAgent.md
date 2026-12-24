"""Shared limits for the JSON filters and native hook entry point."""

import os
import sys
import threading


def disabled(event):
    flags = os.environ.get("GUARDRAILS_DISABLE", "").split(",")
    return "1" in flags or event in flags


def read_input():
    # Also bound stdin when a standalone caller forgets to close its pipe.
    timer = threading.Timer(3, os._exit, args=(124,))
    timer.daemon = True
    timer.start()
    limit = 2 * 1024 * 1024
    data = sys.stdin.buffer.read(limit + 1)
    if len(data) > limit:
        sys.exit("hook input exceeds 2 MiB")
    return data.decode("utf-8", errors="replace")
