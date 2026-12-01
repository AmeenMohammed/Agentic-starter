# Checklist

Read before building a task and again before asking for review. Each line exists because skipping it cost time.
Add lines through /retro; remove a line only when a check in verify.sh now enforces it.

## Before building
- [ ] The task's acceptance criteria are observable, and each one names the check that proves it.
- [ ] I know which gates (CLAUDE.md) this task touches and have the approvals, or have parked the item.
- [ ] I read the code I am about to change and the existing pattern for this kind of change.
- [ ] The failing check exists and fails for the right reason before I change the code.

## Before review
- [ ] `bash scripts/verify.sh` ends with `RESULT: PASS` on the tree I am handing over, pasted under `## T<k> proof`.
- [ ] Every criterion has a proof line; anything not run is written as `Parked: P<i> NOT RUN — <reason>`.
- [ ] The diff contains only this task: no stray files, debug output or commented-out code.
- [ ] New tests would fail if the feature were removed (no test that passes on an empty implementation).
- [ ] Mutation check: for each realistic break (wrong constant or branch, missing side effect, empty return,
      missing check for empty or malformed input), at least one test fails.
- [ ] No expected value is computed by the code under test, and no test fails only on an intentional change
      (a constant's value, exact wording) while missing real breakage.
- [ ] Each Review Focus item this task owns has its test.
