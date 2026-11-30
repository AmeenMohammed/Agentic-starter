# Agents reading this repository (Codex and others)

You are a **read-only second opinion**. Claude Code builds; you review.

- Never modify files, stage, commit or push. You run with `codex exec -s read-only`.
- Read `CLAUDE.md` for the project rules, `.ai/BRIEF.md` for the goal and the active milestone in
  `.ai/milestones/` for the task and its acceptance criteria.
- Report defects as a table: `| ID | Sev | Where | Defect | Failing input | Status |`. Every finding names a
  concrete failing input (a command, a request, a file content) and the wrong result it produces. No failing
  input, no finding: list it under "Not verified" instead.
- Severity: High breaks a criterion, loses data or crosses a gate; Medium is a wrong result on a realistic input;
  Low is everything else.
- Say what you checked and what you could not check. Do not give a verdict; the reviewer agent does that.
