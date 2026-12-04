"""Manage the coding knowledge base checked out at <workspace>/kb.

kb/ is its own private repo (an Obsidian vault), ignored by the workspace repo.
It stays on the working branch, and commits go straight to main with `kb push` (no PRs).

Usage (run through uv, normally via make: `make kb-setup`, `make kb-list`, ...):
  kb setup --repo owner/name
      Clone the knowledge base into kb/ if missing and put it on the working branch.
  kb list [--type T] [--status S] [--tag T] [--repo owner/name]
      List notes with their front matter, optionally filtered.
  kb new <type> <name> [--title "Title"]
      Create <type>s/<name>.md from templates/<type>.md and print its path.
  kb push
      Rebase the working branch onto origin/main (picking up changes made
      elsewhere) and push it to main.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

WORKSPACE = Path(os.environ.get("WS_ROOT") or Path(__file__).resolve().parents[3])
KB_DIR = Path(os.environ.get("KB_DIR") or WORKSPACE / "kb")
WORKING_BRANCH = "rtran-working"
TYPES = ("system", "process", "project", "decision")
SKIP_DIRS = {"templates", "attachments", ".obsidian", ".trash", ".git"}
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


def die(msg: str) -> None:
    raise SystemExit(f"error: {msg}")


def git(*args: str, cwd: Path = KB_DIR) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True)
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        die(f"git {' '.join(args)} failed")
    return result.stdout.strip()


@dataclass
class Note:
    path: Path
    title: str
    meta: dict = field(default_factory=dict)

    def as_list(self, key: str) -> list[str]:
        value = self.meta.get(key) or []
        return [str(v) for v in (value if isinstance(value, list) else [value])]


def parse_note(path: Path) -> Note:
    text = path.read_text(encoding="utf-8")
    meta: dict = {}
    match = FRONT_MATTER.match(text)
    if match:
        try:
            meta = yaml.safe_load(match.group(1)) or {}
        except yaml.YAMLError:
            meta = {"_error": "invalid front matter"}
        text = text[match.end() :]
    heading = re.search(r"^# (.+)$", text, re.MULTILINE)
    return Note(path=path, title=heading.group(1).strip() if heading else path.stem, meta=meta)


def iter_notes(root: Path) -> list[Note]:
    notes = []
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root)
        if rel.parts[0] in SKIP_DIRS or len(rel.parts) == 1:
            continue  # templates, vault config, and top-level README/AGENTS.md/CLAUDE.md
        notes.append(parse_note(path))
    return notes


def cmd_setup(args: argparse.Namespace) -> None:
    if not (KB_DIR / ".git").exists():
        if KB_DIR.exists() and any(KB_DIR.iterdir()):
            die(f"{KB_DIR} exists and is not a git checkout")
        url = (
            args.repo
            if "://" in args.repo or args.repo.startswith("git@")
            else (f"https://github.com/{args.repo}.git")
        )
        print(f"Cloning {url} -> {KB_DIR}", file=sys.stderr)
        git("clone", "--quiet", url, str(KB_DIR), cwd=WORKSPACE)
    git("fetch", "--quiet", "origin")
    current = git("branch", "--show-current")
    if current != WORKING_BRANCH:
        exists = (
            subprocess.run(
                ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{WORKING_BRANCH}"],
                cwd=KB_DIR,
            ).returncode
            == 0
        )
        if exists:
            git("switch", "--quiet", WORKING_BRANCH)
        else:
            git("switch", "--quiet", "--no-track", "-c", WORKING_BRANCH, "origin/main")
    print(f"{KB_DIR} is on {WORKING_BRANCH}")


def cmd_push(args: argparse.Namespace) -> None:
    if not (KB_DIR / ".git").exists():
        die(f"{KB_DIR} not found; run `make kb-setup` first")
    if git("branch", "--show-current") != WORKING_BRANCH:
        die(f"{KB_DIR} is not on {WORKING_BRANCH}")
    if git("status", "--porcelain", "--untracked-files=no"):
        die(f"{KB_DIR} has uncommitted changes; commit them first")
    git("fetch", "--quiet", "origin")
    if git("rev-list", "--count", f"{WORKING_BRANCH}..origin/main") != "0":
        result = subprocess.run(
            ["git", "rebase", "origin/main"], cwd=KB_DIR, text=True, capture_output=True
        )
        if result.returncode != 0:
            sys.stderr.write(result.stdout + result.stderr)
            die(
                "rebase onto origin/main stopped on a conflict; resolve it in kb/, then "
                "`git rebase --continue` (or `git rebase --abort`) and push again"
            )
    ahead = int(git("rev-list", "--count", f"origin/main..{WORKING_BRANCH}"))
    if not ahead:
        print("Nothing to push: kb is up to date with origin/main.")
        return
    git("push", "--quiet", "origin", f"{WORKING_BRANCH}:main")
    print(f"Pushed {ahead} commit(s) to origin/main.")


def cmd_list(args: argparse.Namespace) -> None:
    if not KB_DIR.exists():
        die(f"{KB_DIR} not found; run `make kb-setup` first")
    rows = []
    for note in iter_notes(KB_DIR):
        m = note.meta
        if args.type and m.get("type") != args.type:
            continue
        if args.status and m.get("status") != args.status:
            continue
        if args.tag and args.tag not in note.as_list("tags"):
            continue
        if args.repo and args.repo not in note.as_list("repos"):
            continue
        rows.append(
            (
                str(note.path.relative_to(KB_DIR)),
                str(m.get("type", "?")),
                str(m.get("status", "?")),
                str(m.get("updated", "")),
                note.title,
            )
        )
    if not rows:
        print("No matching notes.")
        return
    widths = [max(len(r[i]) for r in rows) for i in range(4)]
    for row in rows:
        print("  ".join(c.ljust(w) for c, w in zip(row[:4], widths, strict=True)), row[4])


def cmd_new(args: argparse.Namespace) -> None:
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", args.name):
        die("name must be kebab-case, e.g. billing-api")
    template = KB_DIR / "templates" / f"{args.type}.md"
    if not template.exists():
        die(f"missing template {template}")
    dest = KB_DIR / f"{args.type}s" / f"{args.name}.md"
    if dest.exists():
        die(f"{dest.relative_to(KB_DIR)} already exists")
    title = args.title or args.name.replace("-", " ").capitalize()
    text = template.read_text(encoding="utf-8")
    text = text.replace("{{date}}", dt.date.today().isoformat()).replace("{{title}}", title)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    print(dest)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    setup = sub.add_parser("setup")
    setup.add_argument("--repo", required=True, help="owner/name or git URL of the kb repo")
    setup.set_defaults(func=cmd_setup)

    ls = sub.add_parser("list")
    ls.add_argument("--type", choices=TYPES)
    ls.add_argument("--status")
    ls.add_argument("--tag")
    ls.add_argument("--repo")
    ls.set_defaults(func=cmd_list)

    new = sub.add_parser("new")
    new.add_argument("type", choices=TYPES)
    new.add_argument("name", help="kebab-case file name, without .md")
    new.add_argument("--title")
    new.set_defaults(func=cmd_new)

    sub.add_parser("push").set_defaults(func=cmd_push)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
