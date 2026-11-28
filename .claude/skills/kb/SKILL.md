---
name: kb
description: Read from and write to the coding knowledge base in kb/ (a private Obsidian vault of system docs, runbooks/processes, planned code projects, and design decisions). Use before starting work on a system or repo (check for existing notes), when the user asks how something works or how to do a procedure, when planning a code project, or when the user says to document, note, or remember something about a system or coding process. Personal or day-to-day notes belong in Notion, not here.
argument-hint: [what to look up or document]
---

# kb

`kb/` is a checkout of the private knowledge base repo. The workspace repo ignores it. Its own `kb/CLAUDE.md` has the full note conventions; read it before writing notes.

If `kb/` is missing, run `make kb-setup`.

## Looking things up

1. Find candidate notes:

   ```bash
   make kb-list                          # everything
   make kb-list REPO=owner/name          # notes about a repo you're about to work on
   make kb-list TYPE=project STATUS=planned
   make kb-list TAG=payments
   ```

2. Grep the vault for terms, names, and errors (`grep -rn "term" kb --include=*.md`), and follow `[[wikilinks]]` to related notes.
3. Read the relevant notes in full before acting on them. If a note contradicts the code, trust the code and fix the note.

When starting work on a repo under `repos/`, run `make kb-list REPO=owner/name` first. Mention to the user any gotchas or process notes that apply.

## Writing things down

Write back when a session learns something durable: a non-obvious gotcha, a procedure that worked, a changed step, an architecture fact, a project status change, or a decision and its reasons. Don't log routine work or anything already obvious from the code. Never write secret values; say where they live instead.

1. Update the existing note if there is one. Otherwise create one from the template:

   ```bash
   make kb-new TYPE=system NAME=billing-api TITLE="Billing API"   # prints the new path
   ```

   Types are `system`, `process`, `project`, and `decision`. Fill in the template sections and drop ones that don't apply.

2. Set `updated:` to today, keep `repos:` and `tags:` accurate, and link related notes with `[[note-name]]`.
3. Commit in `kb/` on `rtran-working`, one commit per change:

   ```bash
   git -C kb add <files> && git -C kb commit -m "<what changed>"
   ```

4. Tell the user what you added or changed. Promote to the remote only when they ask (see below).

## Promoting to the remote

`kb/` uses the same flow as the workspace repo, through the `promote` skill with `IN=kb`:

```bash
make promote-list IN=kb
make promote-start IN=kb NAME=<name> COMMITS="<sha> ..."   # worktree at repos/kb/worktrees/<name>
# push + gh pr create from that worktree (confirm with the user first)
make promote-sync IN=kb                                     # after the squash merge
```
