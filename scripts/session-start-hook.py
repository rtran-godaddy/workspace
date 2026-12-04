#!/usr/bin/env python3
"""Antigravity SessionStart hook wrapper for `make session-start`.

Runs `make -s -i --no-print-directory session-start` in the workspace root and
emits Antigravity's `injectSteps` JSON when it prints anything. Always exits 0
so a failing repo hook never blocks a new session.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


def run(workspace: Path | None = None) -> dict:
    root = workspace or Path(__file__).resolve().parent.parent
    try:
        result = subprocess.run(
            ["make", "-s", "-i", "--no-print-directory", "session-start"],
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=18,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    output = result.stdout.strip()
    if not output:
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": output}}]}


def main() -> None:
    print(json.dumps(run()))


if __name__ == "__main__":
    main()
