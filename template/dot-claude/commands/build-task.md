---
description: Build one task through the loop — failing check first, smallest change, verify, proof — then hand it to /review.
argument-hint: "T<k>"
---

Task: $ARGUMENTS in the active milestone (see `.ai/STATE.md ## Now`).

1. **Load.** Read the task, its criteria and proofs, `.ai/CHECKLIST.md` "Before building", and the code you will
   change. Confirm the gates it touches have approvals; park any that do not in STATE `## Waiting` and build what
   does not depend on them.
2. **Failing check first.** Write the test or reproduction for each criterion. Run it and confirm it fails for
   the reason you expect. A check that passes before the change proves nothing. Before writing each test, name
   the wrong code it would catch, and write its expected values by hand, never computed with the code under test.
3. **Smallest change.** Make the checks pass, following the existing patterns. Stay inside the milestone budget.
   If you would need to change an unrelated area or break the budget, stop and ask.
4. **Verify.** Run `bash scripts/verify.sh`.
   - FAIL: read the first failing step, then follow skill `systematic-debugging`: reproduce it, find the root
     cause, and test one hypothesis at a time before changing code. Verify again. After three failed attempts on
     the same cause, stop: write what you tried in STATE and ask the human one diagnostic question.
   - PASS: paste the RESULT line exactly under `## T<k> proof` in `.ai/evidence/M<n>.md`, then one line per
     criterion: `P<i>: <command> -> <observed result>`.
5. **Hand over.** Go through the CHECKLIST "Before review", update STATE `## Now`, then run `/review T<k>`.

Never tick the task yourself before the review approves this tree. The file guard refuses it anyway.
