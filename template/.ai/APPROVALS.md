# Approvals

Append-only. One row per human approval of a gated change (CLAUDE.md "Gates"). Exact format, checked at commit:
`| YYYY-MM-DD | <gate number> | <what, naming each path in backticks> | <the human's own words> |`
A path covers itself; a directory path ending in `/` covers what is under it only when it is at least two levels
deep (`.claude/hooks/`, not `.claude/`). Escape a literal pipe as `\|`.

| Date | Gate | What | Human's words |
|---|---|---|---|
