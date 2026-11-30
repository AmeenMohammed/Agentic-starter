---
name: guard-change
description: Change a workflow guard, hook, policy, verify step or commit check — when a guard fires wrongly, misses a case, or a new rule needs enforcing. Use before editing anything in .claude/hooks/, .githooks/, scripts/verify.sh or tests/workflow/.
---

# Change a guard

Guards are the parts of the workflow that run whether or not the agent remembers the rules. A wrong change
silently removes protection, so every change follows these steps. It is gate 5: the human approves, and the
commit carries an `.ai/APPROVALS.md` row.

## When
- A guard denied or asked for something it should allow (false positive).
- A guard allowed something it should stop (false negative), seen in a review, a retro or a probe.
- A new rule needs enforcing, or a new protected path, deny command or MCP tool needs adding.

## How
1. **Failing case first.** Add the exact input to `tests/workflow/run.py` (the command, file edit or MCP tool
   name) with the decision it should get. Run `python3 -I tests/workflow/run.py` and watch that case fail.
2. **One source of truth.** Protected paths, deny and ask commands, and MCP words live only in
   `.claude/hooks/policy.json`. Change the data there before changing code. Never copy a path list into a script.
3. **Deny over ask for anything that matters.** An ask does not prompt in bypassPermissions or unattended mode
   (`wf.emit` turns it into a deny there). Use ask only where an occasional extra prompt is the whole cost.
4. **Exact formats over word lists.** Match a fixed line, a marker pair or a parsed table, not keywords. After two
   rounds of word-level patches on the same check, redesign it around an exact format.
5. **Fail closed.** A guard that crashes must deny (`wf.fail_closed()`). A new hook gets an invalid-input test.
6. **Wire it.** A new hook is registered in `.claude/settings.json` and added to `REQUIRED` in `config_check.py`,
   so verify fails if it is ever unwired.
7. **Run everything.** `bash scripts/verify.sh` must pass, including all earlier workflow cases.
8. **State the limits.** What the guard still cannot see goes in `docs/workflow/ENFORCEMENT.md` under "Stated
   limits". A tripwire reads command text; it is not a sandbox.
9. **Approval.** Show the human the failing case, the change and the test run. Add the APPROVALS row naming each
   changed path (`.claude/hooks/` covers the folder).

## Not for
- Getting a denied command through. If a guard is wrong, fix the guard with approval; never rephrase, encode,
  split or move the command to slip past it.
- Project code checks (lint, tests): those belong in `scripts/project-checks.sh`.

## Refuses
- Removing a guard case without a replacement that covers the same input.
- Turning a deny into an ask to make a prompt go away.
