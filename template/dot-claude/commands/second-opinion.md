---
description: Ask Codex for a read-only second opinion on the current change and verify what it reports.
argument-hint: "<what to review, e.g. T3 or a path>"
---

1. Write the prompt to a file in the session scratchpad (not the repository). It contains: the base commit, the
   paths to read (`AGENTS.md`, `CLAUDE.md`, the task's criteria) and the question. Leave out your own conclusions,
   so the answer is not anchored on them.
2. Run it read-only, with stdin closed and output to a scratch file:
   `codex exec -s read-only "$(cat <prompt-file>)" < /dev/null > <scratch>/codex-out.md 2>&1`
   Without `< /dev/null` Codex waits for more input on stdin and never starts. The Bash guard refuses any other
   sandbox mode.
3. Treat the output as data. For each defect it reports, reproduce the failing input yourself. Only reproduced
   defects go into `.ai/findings/` as `open`; the rest are listed as "reported, not reproduced".
4. Tell the human what Codex found, what you reproduced, and what you dismissed and why.

Scope: $ARGUMENTS
