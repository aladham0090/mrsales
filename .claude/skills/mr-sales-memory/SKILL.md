---
name: mr-sales-memory
description: Read and update the Mr.Sales project logbook (PROJECT_MEMORY.md). Invoke at the START of any Mr.Sales session to load current status, after EVERY step that changes what's built / in progress / decided, and at the END of a session to leave the next one a clean handoff.
---

# Mr.Sales Project Memory

This skill maintains **`PROJECT_MEMORY.md`** at the repository root — the same
directory as `ARCHITECTURE.md`, `SUPPLIER_INVENTORY_ARCHITECTURE.md`, and
`How it works.txt`. On this machine that is `/root/apps/mrsales/PROJECT_MEMORY.md`;
never hardcode a path from another machine — resolve it as
`<repo root>/PROJECT_MEMORY.md` (`git rev-parse --show-toplevel` if unsure).

`PROJECT_MEMORY.md` is a **logbook of where we are**, not a design doc. The
technical decisions live in `ARCHITECTURE.md` and
`SUPPLIER_INVENTORY_ARCHITECTURE.md`; git history holds the full change record.
This file exists so any new session can, in under a minute, answer three
questions: **what is built, where are we standing right now, and what is next.**

## When invoked at the START of a session

1. Read `PROJECT_MEMORY.md` in full.
2. Look near the top for an "Owner instruction: tomorrow's first reply" (or
   similarly named) section — a standing instruction from the owner (Dr. Adham)
   for exactly how to open the *next* session. If the owner's opening message
   matches it (e.g. "give me the morning report"), follow it precisely,
   including any exact wording it specifies, before doing anything else. Once
   acted on, fold it into "Recently Completed" and delete the standalone
   section so a later unrelated session doesn't re-trigger it.
3. Cross-check "Current State" against reality before trusting it:
   - `git log --oneline -15` — confirm the last recorded commit is still the
     tip, or see what landed since.
   - `git status` — catch uncommitted/staged work the file doesn't mention.
   - If the file and reality disagree, **reality wins** — update the file.
4. Summarize the current state and the next planned step back to the owner
   before starting new work, so they can redirect if priorities changed.

## After EVERY step (the core loop — do not batch this to end-of-session)

A "step" is any unit of work that changes what is built, what is in progress,
or what has been decided: a feature wired, a bug fixed, a commit made, a live
test passed or failed, an owner decision taken, a scope change. As soon as one
lands, update `PROJECT_MEMORY.md`:

1. Move the finished item from "In Progress" / "Next Steps" into
   "Recently Completed" (newest first; keep ~10 entries — older history is in
   `git log`, don't duplicate it). Record the commit hash if one was made,
   and whether it was code-reviewed only or actually verified live.
2. Update "Current State" if the change affects what's built and working
   (test counts, new modules, new screens).
3. Re-order "Next Steps" — what is immediately next, in priority order.
4. Put anything needing a business decision under
   "Open Questions / Waiting on Owner".
5. Bump "Last updated" at the top.
6. Keep every entry to one or two factual lines. If a fix took two attempts or
   a live test contradicted `flutter analyze`, say so in one line — those
   lessons are the point.

## At the END of a session

- Do the "after every step" update for whatever the last step was.
- If the owner gave an instruction for how to open the next session, add it as
  the "Owner instruction: tomorrow's first reply" section at the top.
- Make sure "In Progress" honestly reflects any uncommitted/staged changes and
  what they are for, so the next session isn't surprised by a dirty tree.
- If the owner asked for confirmation that memory was saved, the saved file is
  the proof — make the write before sending that confirmation.

## File structure to maintain

```markdown
# Mr.Sales — Project Memory

Last updated: YYYY-MM-DD

## Owner instruction: tomorrow's first reply   (only when one is pending)

## Current State
(2-4 sentences: what the product does today — backend + mobile — and test status)

## In Progress
(what's being worked on right now, including uncommitted/staged changes and why)

## Recently Completed
(last ~10 steps/commits, newest first, one line each, with commit hashes)

## Next Steps
(ordered list of what comes next)

## Open Questions / Waiting on Owner
(anything needing a business decision before proceeding)

## Standing Instructions
(durable constraints: deadlines, API-request budgets, "wire to real API not mocks", etc.)
```

## Notes

- Commit `PROJECT_MEMORY.md` changes with a message like
  `Update memory: <what changed>` (matches existing history).
- This is a project-scoped skill — it only loads when Claude Code runs inside
  the Mr.Sales repo.
