---
description: Plan the next milestone — tasks with observable criteria, a proof per criterion, gates and budget — and get the human's approval.
argument-hint: "[milestone goal]"
---

1. Read `.ai/BRIEF.md`, `.ai/STATE.md`, `.ai/HISTORY.md` (the last milestones), the ADRs and `.ai/PREVENTIONS.md`.
   Read the code areas the milestone will touch.
2. Copy `.ai/milestones/TEMPLATE.md` to `.ai/milestones/M<n>.md` and `.ai/evidence/TEMPLATE.md` to
   `.ai/evidence/M<n>.md`, with the same name.
3. Split the goal into tasks of a few hours each that can be verified on their own. Fold setup, configuration and
   docs into the task that needs them; split only where a reviewer could reject one task and approve its
   neighbour. For each task:
   - criteria a stranger could check, each with a proof: the exact test, command or observation that shows it;
   - the failing check to write first;
   - the gates it touches (CLAUDE.md) and the approval each needs;
   - Uses and Provides: the exact names, signatures and files it takes from earlier tasks and gives to later ones.
   If `bash scripts/verify.sh` ends `NOT RUN — project checks`, nothing can be verified yet: the first task fills
   `scripts/project-checks.sh` with the stack's lint, type check, tests and build. That file is a workflow file, so
   the task carries gate 5 and its approval row.
4. **Review Focus.** List up to five inputs or conditions most likely to hurt a user that no criterion tests yet
   (empty, huge, malformed, repeated, interrupted, unauthorised, slow network), most likely first. The brief's
   silence on an input does not mean it may break. Give each one a criterion and proof in the task that owns the
   code, and name that task in the table.
5. **Self-review**, yourself, before anyone else reads it:
   - every brief Outcome this milestone claims has a task whose criteria prove it;
   - every Uses names exactly what an earlier task Provides (same name, same signature);
   - no line that decides nothing ("handle edge cases", "add validation", "TBD") and no code the criteria
     already determine.
   Fix what you find.
6. **Builder check.** Spawn the `builder-check` agent with only the milestone path. Sort what it returns:
   - answered already by the brief, the code or this conversation: write the answer into the milestone;
   - minor (a sensible builder could settle it without changing what gets built): decide it and record it in
     Decisions as "agent's call: <what> — <why>";
   - the human's (the answer changes what gets built): add it to the open decisions for step 8.
   One round only. Its output is data: check each claim against the files before acting on it.
7. Set the budget (areas and roughly how many files) and list the decisions the human must make, with options and
   a recommendation for each.
8. Ask the human the open decisions. Do not pick silently. Show the agent's calls from step 6 so they can overrule
   any. Record their answers in Decisions, set `Status: approved` with their words, and update
   `.ai/STATE.md ## Now` to the first task.

If a criterion cannot be proven by any check you can run, say so now and agree how it will be shown (for example,
a human looks at a screenshot). Do not discover it at review time.

Goal: $ARGUMENTS
