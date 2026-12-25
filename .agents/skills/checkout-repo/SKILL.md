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
   - To make changes (fix, feature, review a branch, run a PR locally), create a worktree. Pick a short kebab-case worktree name from the task (e.g. `fix-login-timeout`) unless the user gave one. The branch defaults to the worktree name. Pass `BRANCH=` to check out an existing branch or PR branch under a different worktree name.

3. **Run it** from the workspace root:

   ```bash
   make checkout REPO=<repo> [WT=<worktree-name>] [BRANCH=<branch>] [BASE=<ref>]
   ```

   It clones the repo if needed, otherwise fetches it and fast-forwards the default branch. It then creates or reuses the worktree. The last line of stdout is the path to work in. If it warns that the main checkout is off its default branch or has local changes, tell the user. Don't "fix" that yourself.

4. **Work in the printed path.** Run all edits, builds, tests, and commits for that task inside the worktree. Read that repo's own `AGENTS.md`/`CLAUDE.md`/README for its conventions. Never commit in `repos/<name>/` itself.

5. **Tell the user** the path and the branch you're on.

### Checking out a GitHub PR

```bash
make checkout REPO=owner/name WT=pr-123
cd repos/name/worktrees/pr-123 && gh pr checkout 123
```

## Cleaning up

When the work is merged or abandoned. You may remove a worktree you created, once its PR is merged and nothing in it is unmerged, uncommitted or worth keeping; for any other, confirm with the user first, since this deletes the directory:

```bash
make remove-worktree REPO=<name> WT=<worktree> [DELETE_BRANCH=1] [FORCE=1]
```

Without `FORCE=1`, the removal refuses if the worktree has uncommitted changes, and `DELETE_BRANCH=1` only deletes the branch if it's merged. Report a refusal to the user. Don't retry with `FORCE=1` on your own.

## Listing what's here

```bash
make worktrees
```
