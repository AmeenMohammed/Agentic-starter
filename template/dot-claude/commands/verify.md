---
description: Run scripts/verify.sh, read the result and record it as proof.
argument-hint: "[T<k>]"
---

1. Run `bash scripts/verify.sh`. Its last line is one of:
   - `RESULT: PASS — stamped tree <fp>`: the current tree is verified. Paste the line exactly under
     `## T<k> proof` when a task is in progress ($ARGUMENTS).
   - `RESULT: FAIL — <steps>`: fix the first failing step. Never edit a check to make it pass unless the check
     itself is wrong, and then that is a workflow change (gate 5).
   - `RESULT: NOT RUN — <reason>`: nothing was verified. Usually `scripts/project-checks.sh` is not filled in
     yet: ask the human for the project's lint, test and build commands.
2. Any edit after a PASS changes the tree, and the stamp no longer matches. Verify again before review or commit.
