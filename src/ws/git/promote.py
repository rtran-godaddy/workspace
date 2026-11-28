"""Promote commits from a working-branch checkout to a PR branch.

A working checkout (the workspace repo itself, or kb/) always stays on its
working branch (default: rtran-working), one commit per change. To get changes
onto the remote, cherry-pick the ones we're sure of into a worktree under
repos/<repo>/worktrees/<name>, then push and open a PR from there.

Usage (run through uv, normally via make: `make promote-list`, etc.):
  promote list
      Commits on the working branch that aren't on origin/main yet.
  promote start <worktree-name> <commit>...
      Create/update repos/<repo>/worktrees/<worktree-name> (branch <worktree-name>
      from origin/main) and cherry-pick the commits into it in working-branch
      order. Commits already in that branch are skipped. Prints the worktree path.
  promote sync [--pr N]...
      After PRs merge (squash merges are expected): fetch origin, drop working
      commits that went out in merged PRs (matched against each PR's original
      commits at refs/pull/N/head), and rebase the rest onto origin/main.

Options:
  --checkout PATH         the working checkout (default: the workspace root)
  --working-branch NAME   working branch (default: rtran-working)
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

# src/ws/git/promote.py -> workspace root. WS_ROOT overrides it (used by tests).
WORKSPACE = Path(os.environ.get("WS_ROOT") or Path(__file__).resolve().parents[3])
DEFAULT_WORKING_BRANCH = "rtran-working"
UPSTREAM = "origin/main"

# The working checkout being promoted from; set from --checkout in main().
CHECKOUT = WORKSPACE


def git(*args: str, cwd: Path | None = None, check: bool = True) -> str:
    result = subprocess.run(["git", *args], cwd=cwd or CHECKOUT, text=True, capture_output=True)
    if check and result.returncode != 0:
        sys.stderr.write(result.stderr)
        raise SystemExit(f"error: git {' '.join(args)} failed")
    return result.stdout.strip()


def die(msg: str) -> None:
    raise SystemExit(f"error: {msg}")


def unpromoted(base: str, branch: str, cwd: Path | None = None) -> list[str]:
    """SHAs on `branch` with no patch-equivalent on `base`, oldest first."""
    out = git("cherry", base, branch, cwd=cwd)
    return [line[2:] for line in out.splitlines() if line.startswith("+ ")]


def cmd_list(args: argparse.Namespace) -> None:
    git("fetch", "--quiet", "origin")
    shas = unpromoted(UPSTREAM, args.working_branch)
    if not shas:
        print(f"Nothing to promote: {args.working_branch} matches {UPSTREAM}.")
        return
    for sha in shas:
        print(git("log", "-1", "--format=%h %s", sha))


def cmd_start(args: argparse.Namespace) -> None:
    wb = args.working_branch
    # Resolve the requested commits and order them as they appear on the working branch.
    wanted = {git("rev-parse", "--verify", f"{c}^{{commit}}") for c in args.commits}
    order = git("rev-list", "--reverse", f"{UPSTREAM}..{wb}").splitlines()
    missing = wanted - set(order)
    if missing:
        die(f"not on {wb} (or already in {UPSTREAM}): {', '.join(sorted(m[:9] for m in missing))}")
    picks = [sha for sha in order if sha in wanted]

    # Create or reuse the worktree through the standard checkout script.
    url = git("remote", "get-url", "origin")
    proc = subprocess.run(
        [str(WORKSPACE / "scripts" / "checkout-repo.sh"), url, args.name],
        cwd=WORKSPACE,
        text=True,
        stdout=subprocess.PIPE,
    )
    if proc.returncode != 0:
        die("checkout-repo.sh failed")
    wt = Path(proc.stdout.strip().splitlines()[-1])

    if git("status", "--porcelain", cwd=wt):
        die(f"{wt} has uncommitted changes; resolve them first")

    # Bring the working branch's objects into the clone.
    git("fetch", "--quiet", str(CHECKOUT), f"refs/heads/{wb}", cwd=wt)

    # Skip anything already in the PR branch (e.g. re-running to add more commits).
    head = git("rev-parse", "HEAD", cwd=wt)
    already = {
        line[2:]
        for line in git("cherry", head, "FETCH_HEAD", cwd=wt).splitlines()
        if line.startswith("- ")
    }
    for sha in picks:
        subject = git("log", "-1", "--format=%h %s", sha)
        if sha in already:
            print(f"skip (already applied): {subject}", file=sys.stderr)
            continue
        result = subprocess.run(["git", "cherry-pick", sha], cwd=wt, text=True, capture_output=True)
        if result.returncode != 0:
            sys.stderr.write(result.stdout + result.stderr)
            die(
                f"cherry-pick of {subject} conflicted in {wt}; resolve there, then "
                "`git cherry-pick --continue` and re-run to pick the rest"
            )
        print(f"picked: {subject}", file=sys.stderr)

    print(wt)


PR_REF_PREFIX = "refs/promote/pr"


def patch_ids(*rev_args: str) -> dict[str, str]:
    """Map patch-id -> commit for the non-merge commits selected by rev_args."""
    log = subprocess.run(
        ["git", "log", "-p", "--no-merges", "--format=commit %H", *rev_args],
        cwd=CHECKOUT,
        capture_output=True,
        check=True,
    )
    out = subprocess.run(
        ["git", "patch-id", "--stable"],
        cwd=CHECKOUT,
        input=log.stdout,
        capture_output=True,
        check=True,
        text=False,
    ).stdout.decode()
    return dict(line.split() for line in out.splitlines() if line.strip())


def merged_prs() -> list[str]:
    out = subprocess.run(
        [
            "gh",
            "pr",
            "list",
            "--state",
            "merged",
            "--base",
            "main",
            "--limit",
            "1000",
            "--json",
            "number",
            "--jq",
            ".[].number",
        ],
        cwd=CHECKOUT,
        text=True,
        capture_output=True,
    )
    if out.returncode != 0:
        sys.stderr.write(out.stderr)
        die("could not list merged PRs with gh (pass --pr N to name them yourself)")
    return out.stdout.split()


def cmd_sync(args: argparse.Namespace) -> None:
    """Rebase the working branch onto origin/main, dropping promoted commits.

    PRs are squash-merged, so the commits on main don't match the working
    branch's commits. GitHub keeps each PR's original (cherry-picked) commits at
    refs/pull/N/head, and those have the same patch-ids as the working-branch
    commits they came from. So: fetch the merged PRs' heads, drop working commits
    whose patch-id appears in them, and rebase the rest onto origin/main.
    """
    wb = args.working_branch
    if git("branch", "--show-current") != wb:
        die(f"{CHECKOUT} is not on {wb}")
    if git("status", "--porcelain", "--untracked-files=no"):
        die(f"{CHECKOUT} has uncommitted changes; commit or stash first")
    git("fetch", "--quiet", "origin")

    prs = args.pr or merged_prs()
    pr_refs = [f"{PR_REF_PREFIX}/{n}" for n in prs]
    if prs:
        git(
            "fetch",
            "--quiet",
            "--force",
            "origin",
            *[f"refs/pull/{n}/head:{PR_REF_PREFIX}/{n}" for n in prs],
        )

    base = git("merge-base", wb, UPSTREAM)
    mine = patch_ids(f"{base}..{wb}")  # patch-id -> working commit
    promoted = patch_ids(*pr_refs, "--not", UPSTREAM) if pr_refs else {}
    drop = sorted(sha for pid, sha in mine.items() if pid in promoted)
    before = len(mine)

    env = {
        **os.environ,
        "GIT_SEQUENCE_EDITOR": f'"{sys.executable}" -m ws.git.promote _drop-todo',
        "PROMOTE_DROP": " ".join(drop),
    }
    result = subprocess.run(
        ["git", "rebase", "-i", "--empty=drop", UPSTREAM],
        cwd=CHECKOUT,
        text=True,
        capture_output=True,
        env=env,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stdout + result.stderr)
        die(
            "rebase stopped on a conflict; resolve it, then `git rebase --continue` "
            "(or `git rebase --abort` to go back)"
        )
    after = int(git("rev-list", "--count", f"{UPSTREAM}..{wb}"))
    print(
        f"{wb} rebased onto {UPSTREAM}: {before - after} commit(s) now upstream, "
        f"{after} still unpromoted."
    )


def drop_todo(todo_path: str) -> None:
    """GIT_SEQUENCE_EDITOR hook: turn `pick <sha>` into `drop <sha>` for PROMOTE_DROP."""
    drop = os.environ.get("PROMOTE_DROP", "").split()
    path = Path(todo_path)
    lines = []
    for line in path.read_text().splitlines(keepends=True):
        parts = line.split(maxsplit=2)
        if (
            len(parts) >= 2
            and parts[0] in ("pick", "p")
            and any(full.startswith(parts[1]) for full in drop)
        ):
            line = "drop " + line.split(maxsplit=1)[1]
        lines.append(line)
    path.write_text("".join(lines))


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "_drop-todo":
        drop_todo(sys.argv[2])
        return
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--checkout", type=Path, default=WORKSPACE)
    parser.add_argument("--working-branch", default=DEFAULT_WORKING_BRANCH)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(func=cmd_list)
    start = sub.add_parser("start")
    start.add_argument("name", help="worktree and branch name")
    start.add_argument("commits", nargs="+", help="commits from the working branch")
    start.set_defaults(func=cmd_start)
    sync = sub.add_parser("sync")
    sync.add_argument(
        "--pr",
        action="append",
        metavar="N",
        help="merged PR number to sync against (repeatable; default: all merged PRs via gh)",
    )
    sync.set_defaults(func=cmd_sync)
    args = parser.parse_args()
    global CHECKOUT
    CHECKOUT = args.checkout.resolve()
    if not (CHECKOUT / ".git").exists():
        die(f"{CHECKOUT} is not a git checkout")
    args.func(args)


if __name__ == "__main__":
    main()
