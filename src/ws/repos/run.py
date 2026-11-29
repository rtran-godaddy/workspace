"""Run a command inside a repo checkout under repos/, in that repo's own uv environment.

Used by the workspace Makefile: the generic `make run` target and the `repo_run`
helper that per-repo shortcut files (repos/<name>/ws.mk) call.

Usage (normally via make):
  repo-run <name> [--wt WORKTREE] [--with-env] -- <command>...

- Without --wt the command runs in the main checkout, repos/<name>. It's read-only,
  so uv runs with --frozen and never rewrites uv.lock there.
- A checkout without pyproject.toml gets an isolated throwaway environment, so it never
  picks up the workspace's .venv.
- With --wt it runs in repos/<name>/worktrees/<WORKTREE>. That's meant for testing
  work in progress.
- Credentials live in one place, the workspace's .env. With --with-env (the Makefile
  passes it only for repos allowlisted in WS_INCLUDE_REPOS) uv loads that file for the
  command. Other repos get no env file, so cloned third-party code never sees secrets.
- Make and uv variables from the workspace (MAKEFLAGS, VIRTUAL_ENV, ...) are dropped,
  so the repo's own make and uv see a clean environment.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

WORKSPACE = Path(os.environ.get("WS_ROOT") or Path(__file__).resolve().parents[3])

# Inherited from the workspace's make/uv; they would leak workspace settings into the repo.
# WS_CMD / WS_ARGS carry `make run CMD=` / ws.mk ARGS= text to the recipe shell; the
# command has already been built from them by the time it runs.
DROP_ENV = (
    "MAKEFLAGS",
    "MFLAGS",
    "MAKELEVEL",
    "MAKEOVERRIDES",
    "VIRTUAL_ENV",
    "UV_PROJECT",
    "WS_CMD",
    "WS_ARGS",
)


def die(msg: str) -> None:
    raise SystemExit(f"error: {msg}")


@dataclass
class Invocation:
    checkout: Path
    label: str
    argv: list[str]
    env: dict[str, str]


def build(
    name: str,
    wt: str | None,
    command: list[str],
    environ: dict[str, str],
    with_env: bool = False,
) -> Invocation:
    if not command:
        die("no command given")
    if "/" in name or name in ("", ".", ".."):
        die(f"repo must be a directory name under repos/, got {name!r}")
    root = WORKSPACE / "repos" / name
    if not root.is_dir():
        die(f"{root} not found; clone it with `make checkout REPO=owner/{name}`")
    if wt:
        checkout = root / "worktrees" / wt
        if not checkout.is_dir():
            die(f"{checkout} not found; `make worktrees` lists existing worktrees")
        label = f"{name} worktree {wt}"
    else:
        checkout = root
        label = f"{name} main checkout"

    argv = ["uv", "run", "--directory", str(checkout)]
    if not (checkout / "pyproject.toml").is_file():
        # Not a uv project: use a throwaway env, or uv would find the workspace's .venv
        # by walking up from repos/<name>.
        argv += ["--no-project", "--isolated"]
    elif not wt:
        argv.append("--frozen")
    env_file = WORKSPACE / ".env"
    if with_env and env_file.is_file():
        argv += ["--env-file", str(env_file)]
    else:
        argv.append("--no-env-file")
    argv += ["--", *command]

    env = {k: v for k, v in environ.items() if k not in DROP_ENV}
    # The workspace's `uv run` put its own .venv/bin first on PATH; without this, a tool
    # missing from the repo's environment would silently resolve to the workspace's copy.
    workspace_bin = str(Path(sys.prefix) / "bin")
    if sys.prefix != sys.base_prefix and "PATH" in env:
        env["PATH"] = os.pathsep.join(
            p for p in env["PATH"].split(os.pathsep) if p.rstrip("/") != workspace_bin
        )
    return Invocation(checkout=checkout, label=label, argv=argv, env=env)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("name", help="repo directory name under repos/")
    parser.add_argument("--wt", help="worktree name (default: the main checkout)")
    parser.add_argument(
        "--with-env", action="store_true", help="load the workspace .env (trusted repos only)"
    )
    argv = sys.argv[1:]
    # Everything after the first `--` is the command, untouched by argparse.
    split = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_args(argv[:split])
    command = argv[split + 1 :]
    inv = build(args.name, args.wt or None, command, dict(os.environ), args.with_env)
    print(f"[repo-run] {inv.label}: {' '.join(command)}", file=sys.stderr)
    sys.exit(subprocess.run(inv.argv, env=inv.env).returncode)


if __name__ == "__main__":
    main()
