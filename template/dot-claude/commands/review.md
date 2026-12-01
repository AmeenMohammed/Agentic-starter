---
description: Fresh-context review of one task, with fix rounds until approved; then tick it.
argument-hint: "T<k>"
---

Task: $ARGUMENTS in the active milestone.

1. **Precondition.** `## T<k> proof` holds the PASS line for the current tree. If not, run /verify first.
2. **Review.** Spawn the `reviewer` agent with ONLY: the milestone path, the task ID, and (in a fix round) the
   round number and the previous report's section. No summary of the build and no hints about what to look for.
3. **Record.** Paste the report verbatim, markers included, under a new section in `.ai/evidence/M<n>.md`:
   `## T<k> review` the first time, `## T<k> fix round <r>` after that. One report per section.
4. **Second opinions** for risky tasks (gates touched, auth, data, money, concurrency) or when the human asks:
   run the `defect-hunter` agent (plan-blind) and/or `/second-opinion`. Put their candidates in
   `.ai/findings/M<n>-T<k>.md` and reproduce each one yourself before treating it as real.
5. **Verdict.**
   - REJECTED: before fixing anything, check every open finding:
     - Run its failing input. If it does not reproduce, or the "wrong result" is what the criteria or a recorded
       decision require, do not fix it and do not drop it: ask the human, with the input you ran and what you saw.
       Their answer goes in the milestone's Decisions, where the next reviewer reads it.
     - If a finding is unclear, ask before fixing any of them: findings are often related.
     - A finding asking for something no criterion or the brief needs (a feature nothing calls): ask, do not build.
   - Then fix the confirmed findings, the highest severity first, each with its failing input as a test first. Run
     /verify, and go back to step 2 as fix round r+1. After three rounds, stop and ask the human, listing each
     open finding with what you tried and the ruling you propose.
   - APPROVED WITH CHANGES: put the listed items in STATE `## Next` and tick. Do not edit before the tick; any
     edit means a new fix round.
   - APPROVED: tick.
6. **Tick** with Edit: `- [ ] T<k>` becomes `- [x] T<k>`. If the guard refuses, its message says what is missing.
   Supply that; never work around it.
7. **Close.** Update STATE `## Now` to the next task. If the human corrected anything along the way, run /retro.
