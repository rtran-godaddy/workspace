---
name: checkout-repo
description: Clone a repo into this workspace's repos/ directory and/or set up a git worktree for making changes to it. Use when the user wants to clone, check out, pull down, look at, or start working on another repository or branch, or wants to clean up a worktree when they're done.
argument-hint: <owner/repo | url> [worktree-name] [--branch <branch>] [--base <ref>]
---

# checkout-repo

This workspace keeps every other repo under `repos/`:

```
repos/<name>/                      main checkout: default branch only, read-only for us
repos/<name>/worktrees/<worktree>/ one git worktree per piece of work; all edits go here
```

`repos/<name>/worktrees/` is listed in the clone's `.git/info/exclude`, so it never shows up as untracked files in the main checkout.

## Steps

1. **Work out the repo.** Accept `owner/name`, a full git URL, or a name that's already under `repos/`. If you only have a bare name and it isn't in `repos/`, ask which owner/URL it is.

2. **Read-only or changes?**
   - To read, explore, or answer questions, the main checkout is enough. Run the script with no worktree name.
   - To make changes (fix, feature, review a branch, run a PR locally), create a worktree. Pick a short kebab-case worktree name from the task (e.g. `fix-login-timeout`) unless the user gave one. The branch defaults to the worktree name. Pass `--branch` to check out an existing branch or PR branch under a different worktree name.

3. **Run the script** from the workspace root:

   ```bash
   scripts/checkout-repo.sh <repo> [worktree-name] [--branch <branch>] [--base <ref>]
   ```

   It clones the repo if needed, otherwise fetches it and fast-forwards the default branch. It then creates or reuses the worktree. The last line of stdout is the path to work in. If it warns that the main checkout is off its default branch or has local changes, tell the user. Don't "fix" that yourself.

4. **Work in the printed path.** Run all edits, builds, tests, and commits for that task inside the worktree. Read that repo's own `CLAUDE.md`/README for its conventions. Never commit in `repos/<name>/` itself.

5. **Tell the user** the path and the branch you're on.

### Checking out a GitHub PR

```bash
scripts/checkout-repo.sh owner/name pr-123
cd repos/name/worktrees/pr-123 && gh pr checkout 123
```

## Cleaning up

When the work is merged or abandoned (confirm with the user first, since this deletes the directory):

```bash
scripts/remove-worktree.sh <name> <worktree> [--delete-branch] [--force]
```

Without `--force`, the removal refuses if the worktree has uncommitted changes, and `--delete-branch` only deletes the branch if it's merged. Report a refusal to the user. Don't retry with `--force` on your own.

## Listing what's here

```bash
for d in repos/*/; do echo "== $d"; git -C "$d" worktree list; done
```
