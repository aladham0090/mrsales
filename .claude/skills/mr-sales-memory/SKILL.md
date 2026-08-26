---
name: mr-sales-memory
description: Read and update the Mr.Sales project memory (PROJECT_MEMORY.md). Use at the start of any Mr.Sales session to load current status, and at the end of any step that changes what's built, what's in progress, or what's decided.
---

# Mr.Sales Project Memory

This skill maintains `PROJECT_MEMORY.md` (same directory as the repo root:
`D:/Adham/Mr.Sales/PROJECT_MEMORY.md`) as the single running source of truth
for project status across sessions. Treat it as a logbook, not a design doc —
`ARCHITECTURE.md` and `SUPPLIER_INVENTORY_ARCHITECTURE.md` hold the actual
technical decisions; this file just tracks *where we are*.

## When invoked at the start of a session

1. Read `PROJECT_MEMORY.md` in full.
2. Check near the top for any "Owner instruction: tomorrow's first reply" or
   similarly-named section — that's a standing instruction for exactly how
   to open the *next* session, left by the owner at the end of a prior one.
   If the owner's opening message matches what that section describes
   (e.g. asking for a "morning report"), follow it precisely — including
   any exact wording specified — before doing anything else. Once acted on,
   fold that instruction into "Recently Completed" and remove the
   standalone section so it isn't re-triggered on a later session that
   doesn't call for it.
3. Cross-check its "Current State" section against reality before trusting it:
   - `git log --oneline -15` to confirm the last recorded commit is still the
     tip (or see what landed since).
   - `git status` to see if there's uncommitted/staged work the memory file
     doesn't mention yet.
   - If the memory file and reality disagree, reality wins — update the file.
4. Summarize the current state and the next planned step back to the user
   before doing new work, so they can redirect if priorities changed.

## When invoked at the end of a step

Update `PROJECT_MEMORY.md`:

1. Move the just-finished item from "In Progress" / "Next Steps" into
   "Recently Completed" (keep only the last ~10 entries there; older history
   is in git log, don't duplicate it).
2. Update "Current State" if the change affects what's built and working.
3. Update "Next Steps" — what's immediately next, in priority order.
4. Note any open decisions or things flagged for the owner's review under
   "Open Questions / Waiting on Owner".
5. Update the "Last updated" date at the top.

Keep entries terse and factual — one or two lines each. This file should be
skimmable in under a minute.

## File structure to maintain

```markdown
# Mr.Sales — Project Memory

Last updated: YYYY-MM-DD

## Current State
(2-4 sentences: what the product does today, backend + mobile, test status)

## In Progress
(what's actively being worked on right now, including any uncommitted/staged
changes and what they're for)

## Recently Completed
(last ~10 steps/commits, newest first, one line each)

## Next Steps
(ordered list of what comes next)

## Open Questions / Waiting on Owner
(anything that needs a business decision before proceeding)
```
