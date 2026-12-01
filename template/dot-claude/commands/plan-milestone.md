---
description: Plan the next milestone — tasks with observable criteria, a proof per criterion, gates and budget — and get the human's approval.
argument-hint: "[milestone goal]"
---

1. Read `.ai/BRIEF.md`, `.ai/STATE.md`, `.ai/HISTORY.md` (the last milestones), the ADRs and `.ai/PREVENTIONS.md`.
   Read the code areas the milestone will touch.
2. Copy `.ai/milestones/TEMPLATE.md` to `.ai/milestones/M<n>.md` and `.ai/evidence/TEMPLATE.md` to
   `.ai/evidence/M<n>.md`, with the same name.
3. Split the goal into tasks of a few hours each that can be verified on their own. For each task:
   - criteria a stranger could check, each with a proof: the exact test, command or observation that shows it;
   - the failing check to write first;
   - the gates it touches (CLAUDE.md) and the approval each needs.
   If `bash scripts/verify.sh` ends `NOT RUN — project checks`, nothing can be verified yet: the first task fills
   `scripts/project-checks.sh` with the stack's lint, type check, tests and build. That file is a workflow file, so
   the task carries gate 5 and its approval row.
4. Set the budget (areas and roughly how many files) and list the decisions the human must make, with options and
   a recommendation for each.
5. Ask the human the open decisions. Do not pick silently. Record their answers in Decisions, set
   `Status: approved` with their words, and update `.ai/STATE.md ## Now` to the first task.

If a criterion cannot be proven by any check you can run, say so now and agree how it will be shown (for example,
a human looks at a screenshot). Do not discover it at review time.

Goal: $ARGUMENTS
