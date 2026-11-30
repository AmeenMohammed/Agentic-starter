---
description: Recheck a findings file against the current tree — reproduce each failing input, update Status, stop patching word lists.
argument-hint: ".ai/findings/<file>.md"
---

Findings file: $ARGUMENTS

1. Note the current tree (`python3 -I .claude/hooks/wf.py fingerprint`) and the commit range since the last
   recheck.
2. For every row not yet `fixed` or `accepted limit`, run its failing input on the current tree. Set Status to
   `fixed in <sha>` only when you watched it pass; otherwise keep it `open` with what you observed.
3. Look at the fix diff for new defects: a fix that adds a keyword or a regex alternative usually shifts the bug
   to the next phrasing. Add new rows with their own failing inputs.
4. **The two-round rule.** If the same check has needed word-level patches in two rounds, stop patching. Redesign
   it around an exact format (a fixed line, a marker pair, a parsed table). Write down what it still misses under
   "Stated limits", and propose the redesign to the human: it is usually a gate 5 change.
5. Append one line to the Recheck log: date, tree, which IDs changed status and how that was shown.
6. Report: open count by severity, what changed, and what the human must decide.
