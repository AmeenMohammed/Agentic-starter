---
description: Turn a mistake, rejection or human correction into a recorded lesson and a check that catches it next time.
argument-hint: "<what went wrong>"
---

What went wrong: $ARGUMENTS

1. **Name the wrong assumption.** Not "missed a case", but what you believed that was false ("assumed the
   global gitignore was empty", "assumed ask prompts in bypass mode").
2. **Append** one entry to `.ai/MISTAKES.md` (append-only): date · what happened · the wrong assumption · the
   prevention.
3. **Choose the strongest prevention that fits**, in this order:
   1. a check that runs: a test in the project, a case in `tests/workflow/run.py`, a step in verify;
   2. a guard rule (a workflow change: gate 5, use skill `guard-change`);
   3. a `.ai/CHECKLIST.md` line;
   4. none, with the reason (a one-off that cannot recur).

   Before adding one, search `.ai/PREVENTIONS.md`, `.ai/CHECKLIST.md` and the tests for a prevention that already
   covers the same area. Prefer strengthening or widening that one over adding a near-duplicate next to it.
4. Add a `.ai/PREVENTIONS.md` row naming where the prevention runs. For gate 5 preventions, ask the human first.
5. If the same mistake already has a MISTAKES entry, the earlier prevention failed. Say so, and prefer a stronger
   kind of prevention than last time.
