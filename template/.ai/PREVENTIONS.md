# Preventions

Each mistake in MISTAKES.md that can recur gets a row here naming the check that now catches it. A prevention
that is only a reminder is weaker than one that runs: prefer a test, a guard case or a verify step.

| Date | Mistake | Prevention | Where it runs |
|---|---|---|---|
| (starter) | An "ask" guard silently allowed in bypassPermissions mode | Asks become denies when nobody sees the prompt | `.claude/hooks/wf.py` emit, `tests/workflow/run.py` |
| (starter) | Hooks written but never registered, so nothing ran | verify fails when a guard is not wired | `.claude/hooks/config_check.py` |
| (starter) | Word-list checks patched round after round | Exact formats for proof, verdict and approval lines | `.claude/hooks/evidence.py`, `approvals.py` |
| (starter) | A task ticked on a tree nobody reviewed | Tick needs stamp, PASS line and an approving review of the same tree | `guard_files.py`, pre-commit `ticks` |
