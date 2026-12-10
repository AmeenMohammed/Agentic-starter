# Exact formats

Every line a script parses has one exact form. A near miss is an error, never a guess, because word-list matching
was patched round after round in earlier projects and still missed phrasings.

## Verify
- Last line of `scripts/verify.sh`, one of:
  - `RESULT: PASS — stamped tree <40 lowercase hex>` (exit 0)
  - `RESULT: FAIL — <step>;<step>` (exit 1)
  - `RESULT: NOT RUN — <reason>` (exit 3)
- Stamp `.ai/.cache/verify.json`: `{"result": "pass", "fingerprint": "<40 hex>", "at": "<iso time>"}`. Written
  only by verify.sh; the guards deny any other write.

## Evidence: `.ai/evidence/M<n>.md` (same file name as the milestone)
- Section headings, exactly: `## T<k> proof`, `## T<k> review`, `## T<k> fix round <r>`.
- In a proof section: the PASS line pasted exactly, then `P<i>: <command> -> <observed result>` lines.
  A check that could not run: `Parked: P<i> NOT RUN — <reason>`. Any `NOT RUN` blocks the tick.
- In a review or fix-round section: exactly one report between the marker lines
  `<!-- reviewer-report:start -->` and `<!-- reviewer-report:end -->`. Markers anywhere else are an error.
- In the report, the first `Verdict:` line is exactly `Verdict: APPROVED`, `Verdict: APPROVED WITH CHANGES` or
  `Verdict: REJECTED`, and the first `Reviewed tree:` line is `Reviewed tree: <40 hex>`.
- The latest review is the fix round with the highest number, or the review if there is none.
- The report's `### Change shape` holds one line per changed path (`- <status> \`<path>\` — <what changed>`). It is
  orientation for the commit approval, written again whole each round, and no check parses it.

## Changed files: `python3 -I .claude/hooks/wf.py changed-files`
- First line `CHANGED_FILES: <n> · staged against HEAD <sha>` (`first commit, against the empty tree` before the
  first commit; `CHANGED_FILES: 0 · nothing is staged` when the index matches HEAD), then one
  `git diff --cached --name-status -M` line per path.
- Then, when anything is left out: `NOT_STAGED: <n> · left out of this commit` and one line per unstaged change
  (`M`, `D`, ...) or untracked file (`??`).
- Pasted for the human exactly as printed before every commit. Exit 3 outside a git repository.

## Tick: `.ai/milestones/M<n>.md`
- Task lines: `- [ ] T<k> — <title>`, ticked as `- [x] T<k> — <title>`.
- Allowed (file guard) when: the stamp equals the current fingerprint; the proof has the PASS line for that
  fingerprint and no NOT RUN; the latest review is APPROVED or APPROVED WITH CHANGES; its Reviewed tree equals the
  current fingerprint; and it parks nothing.
- At commit (pre-commit `ticks`): each newly ticked task's latest approving review names a tree that has a PASS
  line in its proof.

## Approvals: `.ai/APPROVALS.md` (append-only)
- Row: `| YYYY-MM-DD | <gate> | <what, with each path in backticks> | <the human's words> |`
- Cells are split on unescaped `|`; write a literal pipe as `\|`. Exactly four cells.
- Only backticked paths in the third cell count. A path covers itself exactly (`path:12` is read as `path`). A
  directory ending in `/` covers what is under it only at two or more levels deep (`.claude/hooks/`).
- Pre-commit needs, for every staged gated path (both sides of a rename), a row **added in that commit** that
  covers it, and prints those rows for the human.

## Ledgers
`.ai/APPROVALS.md`, `.ai/MISTAKES.md` and `.ai/HISTORY.md` only grow: the file guard checks each edit, and
pre-commit checks HEAD → staged → working copy line by line.

## ADRs: `.ai/adr/NNNN-title.md`
`Status: Proposed` until the human accepts it. After `Status: Accepted`, the only allowed edit is changing that
line to `Status: Superseded by NNNN`.

## Findings: `.ai/findings/<topic>.md`
`| ID | Sev | Where | Defect | Failing input | Status |`, with Status one of `open`, `fixed in <sha>`,
`accepted limit` or `not reproducible`.

## Commits
One line, `type(scope): summary`, at most 100 characters, with type one of feat, fix, docs, style, refactor, perf,
test, build, ci, chore or revert. No Co-Authored-By or generated-with trailers.
