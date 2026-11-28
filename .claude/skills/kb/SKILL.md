---
name: kb
description: Read from and write to the coding knowledge base in kb/ (a private Obsidian vault of system docs, runbooks/processes, planned code projects, and design decisions). Use before starting work on a system or repo (check for existing notes), when the user asks how something works or how to do a procedure, when planning a code project, or when the user says to document, note, or remember something about a system or coding process. Personal or day-to-day notes belong in Notion, not here.
argument-hint: [what to look up or document]
---

# kb

`kb/` is a checkout of the private knowledge base repo. The workspace repo ignores it. Its own `kb/CLAUDE.md` has the full note conventions; read it before writing notes.

If `kb/` is missing, run `make kb-setup`.

## Pick a toolset: Obsidian CLI if the app is running, otherwise make + grep

The Obsidian CLI (`obsidian`, in `~/.local/bin`) is a remote control for the running Obsidian desktop app. It isn't headless: if the app is closed, any `obsidian` command launches it on the user's desktop. So check first, without launching anything:

```bash
pgrep -f /opt/Obsidian/obsidian >/dev/null && echo running
```

- **Running:** use the Obsidian CLI for lookups and vault health (below). Run it from inside `kb/` so it targets this vault, or pass `vault=kb` as the first parameter.
- **Not running:** use `make kb-list` and grep. Don't start Obsidian just to query it unless the user asks.

Either way, edit note files directly and commit with git. The Obsidian app picks up file changes on its own.

## Looking things up

With the Obsidian CLI (app running):

```bash
cd kb
obsidian search query='billing' format=json                # files matching (words matched separately)
obsidian search:context query='"exact phrase"'             # grep-style path:line: text; quote phrases
obsidian properties path=systems/billing-api.md format=json   # a note's front matter
obsidian backlinks path=systems/billing-api.md format=json    # notes that link here
obsidian links path=systems/billing-api.md                    # notes this one links to
```

Without it, or to filter by front matter:

```bash
make kb-list                          # everything
make kb-list REPO=owner/name          # notes about a repo you're about to work on
make kb-list TYPE=project STATUS=planned
make kb-list TAG=payments
grep -rn "term" kb --include=*.md --exclude-dir=templates
```

`make kb-list` is the reliable way to filter by `type`, `status`, `repos`, or `tags`, and it works with or without the app.

Read the relevant notes in full before acting on them, and follow `[[wikilinks]]` to related notes. If a note contradicts the code, trust the code and fix the note.

When starting work on a repo under `repos/`, run `make kb-list REPO=owner/name` first. Mention to the user any gotchas or process notes that apply.

## Writing things down

Write back when a session learns something durable: a non-obvious gotcha, a procedure that worked, a changed step, an architecture fact, a project status change, or a decision and its reasons. Don't log routine work or anything already obvious from the code. Never write secret values; say where they live instead.

1. Update the existing note if there is one. Otherwise create one from the template:

   ```bash
   make kb-new TYPE=system NAME=billing-api TITLE="Billing API"   # prints the new path
   ```

   Use `make kb-new` rather than `obsidian create ... template=`. It checks the name is kebab-case and sets a proper title; the CLI would use the file name as the title. Types are `system`, `process`, `project`, and `decision`. Fill in the template sections and drop ones that don't apply.

2. Set `updated:` to today, keep `repos:` and `tags:` accurate, and link related notes with `[[note-name]]`.
3. If the app is running, check that the change didn't add broken links:

   ```bash
   (cd kb && obsidian unresolved format=json)    # should list nothing new
   ```

4. Commit in `kb/` on `rtran-working`, one commit per change:

   ```bash
   git -C kb add <files> && git -C kb commit -m "<what changed>"
   ```

5. Tell the user what you added or changed. Promote to the remote only when they ask (see below).

## Vault health (app running)

```bash
cd kb
obsidian unresolved format=json   # [[links]] to notes that don't exist
obsidian orphans                  # notes nothing links to (ignore README.md, CLAUDE.md, templates/)
obsidian deadends                 # notes that link to nothing
```

Use these when the user asks to tidy the vault, or after a large batch of edits. Fix broken links, or create the missing notes when they're worth having.

## Promoting to the remote

`kb/` uses the same flow as the workspace repo, through the `promote` skill with `IN=kb`:

```bash
make promote-list IN=kb
make promote-start IN=kb NAME=<name> COMMITS="<sha> ..."   # worktree at repos/kb/worktrees/<name>
# push + gh pr create from that worktree (confirm with the user first)
make promote-sync IN=kb                                     # after the squash merge
```

Never run `obsidian` commands in a PR worktree under `repos/kb/worktrees/`. It's not the vault the app has open, and the CLI would act on `kb/` instead.
