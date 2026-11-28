---
name: promote
description: Promote commits from this workspace repo's local working branch (rtran-working) to the remote through a PR, by cherry-picking them into a worktree under repos/. Also syncs the working branch after PRs merge. Use when the user wants to push, ship, publish, PR, or "solidify" workspace changes, or asks what hasn't been promoted yet.
argument-hint: [commits or description of what to promote]
---

# promote

This applies to the workspace repo itself. The knowledge base in `kb/` doesn't use PRs; it pushes straight to `main` with `make kb-push` (see the `kb` skill). Other repos under `repos/` use the normal worktree flow (`checkout-repo` skill). The `promote-*` targets accept `IN=<dir>` to promote from another working-branch checkout, should one ever need PRs.

The workspace checkout stays on `rtran-working`, with one commit per change. `main` on the remote only receives commits through PRs. To promote, cherry-pick the chosen commits into a worktree at `repos/workspace/worktrees/<name>` (a separate clone of this repo), then push that branch and open a PR.

## Steps

1. **See what's unpromoted:**

   ```bash
   make promote-list
   ```

   Show the list to the user. If they haven't said which commits to promote, ask them. Don't assume "all".

2. **Pick a name** for the PR branch and worktree, short and kebab-case, describing the change (e.g. `add-promote-skill`). Commits that belong together can share one PR. Unrelated ones get separate PRs.

3. **Cherry-pick into the worktree:**

   ```bash
   make promote-start NAME=<name> COMMITS="<sha> [<sha>...]"
   ```

   The commits are applied in working-branch order on a branch from `origin/main`. Re-running with the same name adds more commits and skips ones already applied. If a commit conflicts, the script stops with the worktree mid-cherry-pick. Resolve it there or report it to the user.

4. **Check the result** in the worktree (the last line printed). Look at `git log --oneline origin/main..`, then run `make setup lint test` there. The worktree is its own clone with its own `.venv`, so this tests exactly what the PR contains. The point is that main only receives work that's known to work.

5. **Push and open the PR.** Confirm with the user first, since this is outward-facing:

   ```bash
   cd repos/workspace/worktrees/<name>
   git push -u origin <name>
   gh pr create --base main --fill   # or write a title/body
   ```

6. **After it merges** (the repo only allows squash merges), sync the working branch and clean up:

   ```bash
   make promote-sync                                                     # drop promoted commits, rebase onto origin/main
   make remove-worktree REPO=workspace WT=<name> DELETE_BRANCH=1 FORCE=1   # FORCE: a squash merge doesn't count as "merged" locally
   ```

   A squash commit on `main` doesn't match the separate commits on `rtran-working`. So `sync` fetches every merged PR's original commits (`refs/pull/N/head`, which GitHub keeps), drops the working commits with the same patch, and rebases the rest onto `origin/main`. Pass `PR=N` to limit it to specific PRs. If the rebase still conflicts, the usual cause is a promoted commit that was edited in the PR before merging. Show the user, and either resolve it or `git rebase --abort`.
