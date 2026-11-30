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
   - REJECTED: fix the open findings (failing input first), run /verify, and go back to step 2 as fix round r+1.
     After three rounds, stop and ask the human.
   - APPROVED WITH CHANGES: put the listed items in STATE `## Next` and tick. Do not edit before the tick; any
     edit means a new fix round.
   - APPROVED: tick.
6. **Tick** with Edit: `- [ ] T<k>` becomes `- [x] T<k>`. If the guard refuses, its message says what is missing.
   Supply that; never work around it.
7. **Close.** Update STATE `## Now` to the next task. If the human corrected anything along the way, run /retro.
