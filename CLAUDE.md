# Personal workspace

Every Claude session starts here. This repo holds my shared tooling: skills, scripts, and workflow docs. All the other repos I work on live under `repos/`.

## Layout

```
.claude/skills/     skills available in every session started here (slash commands too)
scripts/            helper scripts, run from the workspace root
docs/               workflow notes
repos/              cloned repos (gitignored, never committed here)
  <name>/           main checkout, default branch only
    worktrees/
      <worktree>/   git worktree for one piece of work
```

## Rules for repos/

- `repos/<name>/` stays on the default branch with no local edits. Use it only for reading. `scripts/checkout-repo.sh` fast-forwards it.
- All changes happen in a worktree at `repos/<name>/worktrees/<worktree>/`. Create one with the `checkout-repo` skill (`scripts/checkout-repo.sh <repo> <worktree>`). Don't run `git clone` or `git worktree add` by hand.
- Run git, builds, and tests for a task from inside that task's worktree. Each repo under `repos/` has its own conventions, so read its CLAUDE.md/README before changing it.
- Nothing under `repos/` is committed to this workspace repo.
- Remove finished worktrees with `scripts/remove-worktree.sh`, after confirming with me.

## Changing this workspace repo

This repo is the exception to the worktree flow above:

- This checkout always stays on the local branch `rtran-working`. Never switch it to `main`, and never commit to `main` here.
- Make each change as its own commit on `rtran-working`, small and self-contained, with a clear message, so it can be cherry-picked on its own. Don't batch unrelated changes into one commit.
- `rtran-working` is local only and always the newest state. The remote `main` only gets commits we're sure of, through PRs.
- To promote commits, use the `promote` skill (`scripts/promote.py`). It cherry-picks the chosen commits into `repos/workspace/worktrees/<name>` (a clone of this repo), and from there we push and open a PR. PRs are squash-merged. After a merge, `scripts/promote.py sync` drops the promoted commits from `rtran-working` and rebases the rest onto `origin/main`.

## Adding to the workspace

- New skill: `.claude/skills/<skill-name>/SKILL.md`.
- New script: `scripts/`, executable, with a usage comment at the top. List it in README.md.
- Language: write new tooling in Python. Rust may be added later. Bash is OK only for thin wrappers that are mostly git/CLI calls (like the current `checkout-repo.sh` / `remove-worktree.sh`). Once a bash script grows real logic, rewrite it in Python.
