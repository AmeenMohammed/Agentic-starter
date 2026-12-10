---
description: Run one milestone start to finish — plan, then build, review and commit each task, then close it. Stops only for the human's decisions and commit approvals. Run it again to resume.
argument-hint: "[milestone goal] (empty: resume the active milestone)"
---

Goal: $ARGUMENTS

This command chains the loop for one milestone without handing back between steps. Each phase follows the
current text of its own command (`/plan-milestone`, `/build-task`, `/review`), never a shortened version, and
CLAUDE.md wins over all of them. Every step leaves its result in `.ai/`, so a new session running `/milestone`
picks up where the last one stopped.

## 0. Find where things stand
Read `.ai/STATE.md`, `.ai/BRIEF.md` and the newest `.ai/milestones/M<n>.md` (never a `*TEMPLATE*` file).
- **No brief:** stop and ask the human to run `/brief` first. A milestone planned without one is guesswork.
- **A milestone at `Status: planning`:** its decisions are still open. Resume step 1 at them; build nothing.
- **An active milestone** (`Status: approved` or `building`): resume it. If a goal was given and it differs from
  its Goal, ask: finish the active one first, or park it in STATE `## Waiting` and plan the new one. The cursor:
  1. a task ticked in the working copy but not in HEAD's copy (`git show HEAD:.ai/milestones/M<n>.md`; a
     milestone file HEAD does not have counts as nothing ticked) is reviewed but uncommitted: do its commit
     step (2.3) first;
  2. otherwise the first unticked task;
  3. every task ticked and committed: go to Close.
- **No milestone, or the newest is `done`:** plan a new one. With no goal given, propose one from the brief's
  Outcomes (the thinnest slice that works end to end) and ask before planning it.

**Clean start.** Run `git status --short`. Verify fingerprints the whole working tree and pre-commit compares it
with the staged tree, so a change outside `.ai/` that this milestone did not make would block every commit. If one
is there, stop and ask the human to commit it or set it aside (agents cannot stash). Changes from the task being
resumed are fine. Changes only under `.ai/` (an uncommitted brief, findings, retro lines) do not block: stage the
ones that belong to this work with the next commit and name the rest to the human.

## 1. Plan — checkpoint: the human approves the plan
Follow `.claude/commands/plan-milestone.md`. Ask all open decisions in one message, each with options and a
recommendation. Do not build anything until the milestone says `Status: approved` with the human's words.
Then set `Status: building`.

## 2. Each task, in order — checkpoint: the human approves each commit
For every unticked task T<k>, first to last:

1. **Build.** Follow `.claude/commands/build-task.md` steps 1–5: the CHECKLIST "Before review" and the STATE
   update included. Where step 5 says to run `/review`, continue here.
2. **Review.** Follow `.claude/commands/review.md` steps 1–6 (the tick), fix rounds included. Its step 7 `/retro`
   for a human correction records the ledger lines now; a prevention that is a test waits for Close, because a
   change after the tick needs a new review.
3. **Commit.**
   - Run `git status --short`. Stage this task's files by explicit path: its code and tests,
     `.ai/milestones/M<n>.md`, `.ai/evidence/M<n>.md`, `.ai/STATE.md`, and every other `.ai/` file it touched
     (an `.ai/APPROVALS.md` row, `.ai/findings/M<n>-T<k>.md`, retro lines in MISTAKES, PREVENTIONS or CHECKLIST).
     A change outside `.ai/` that this task did not make is not yours, and verify already covered it, so the
     commit cannot leave it out: stop and ask the human.
   - Run `python3 -I .claude/hooks/wf.py changed-files`. A `NOT_STAGED` entry that belongs to this task is missing
     from the commit: stage it first.
   - Show the human that output pasted as printed (never retyped or trimmed), the reviewer's latest Change shape, a
     one-line Conventional Commits message, and the verdict with its reviewed tree. Ask: "Commit T<k>?"
   - Yes: `git commit -m "<message>"`. Changes requested: a change to `.ai/` or the message only is applied and
     asked again; a change to code goes back to step 2 as a fix round (pre-commit refuses a tick whose reviewed
     tree differs from the staged tree). A pre-commit failure: read its message and fix the cause the same way.
4. **Next.** Set STATE `## Now` to the next task, then continue with it.

## Stop and ask, never decide alone
A CLAUDE.md gate without a recorded approval · the budget would break or an unrelated area would change · three
fix rounds without approval · three failed verify attempts on one cause · a criterion no check can prove ·
requirements that conflict · a review finding that does not reproduce or contradicts the criteria. Park the item in STATE `## Waiting` with the exact action the human must take. If a
later task does not depend on it and the parked task left no uncommitted change outside `.ai/`, continue with that
task; otherwise stop (its review and commit would carry the parked task's code).

When no human can answer (unattended mode, or a guard turned an ask into a deny), never commit: park
"commit T<k>" in `## Waiting` with the `changed-files` output and message, and stop. The next task would
otherwise build on an uncommitted tree.

A long session loses detail. After any commit the work can resume cleanly: if the session is long, say so and
suggest the human start a new one and run `/milestone`.

## 3. Close — when every task is ticked and committed
1. Run `/retro` for each rejected review, human correction or repeated mistake in this milestone. A prevention it
   adds can be a real test, so it comes before the final verify.
2. Run `bash scripts/verify.sh` on the final tree. A FAIL caused by a retro test is fixed now (failing input
   first); a FAIL in a task's code is a fix round of that task.
3. Set the milestone's `Status: done`.
4. Append to `.ai/HISTORY.md`: `## M<n> <title> — done YYYY-MM-DD`, then the goal, each task with its commit
   hash, the decisions made, what was left in STATE `## Next`, and any MISTAKES entries recorded.
5. Trim STATE to under its word cap: finished detail now lives in HISTORY. Set `## Now` to
   "M<n> done. Next: try it, then `/milestone <next goal>`".
6. Run `git status --short` and stage every file steps 1–5 changed, retro tests included. Show the output of
   `python3 -I .claude/hooks/wf.py changed-files` as printed and ask for approval to commit `docs: close M<n>`
   (or `test: ...` when a retro added a test).
7. Hand over: what now works, how to try it yourself (exact commands or URL, with a time), the exact push
   command for the human's own terminal, and a suggested next milestone from the brief's Outcomes.
