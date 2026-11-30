# The loop

The workflow is built on one idea: **the agent's claims are worth nothing until a check outside the agent confirms
them.** Each step produces something a script or a fresh reviewer can check, and the next step refuses to start
without it.

```
           ┌──────────────────────── retro: MISTAKES -> PREVENTIONS -> a check ───────────────────────┐
           v                                                                                            │
 brief -> plan-milestone -> build-task ──> verify ──> review ──> tick ──> commit (human) ──> next task  │
                              ^   │          │  FAIL    │ REJECTED                                      │
                              │   └──────────┘          v                                               │
                              └──────────── fix round (max 3, then ask) ───────────────────────────────┘
```

## Inner loop: build and verify
- **Failing check first.** A test that never failed proves nothing. Write it, watch it fail for the right reason,
  then change the code.
- **verify.sh is the only definition of "verified".** It runs the workflow checks, the workflow tests and the
  project checks on a fixed tree, then writes a stamp holding that tree's fingerprint. A tree changed during the
  run fails it.
- **The fingerprint** is a git tree hash of every file not ignored, outside `.ai/`. Editing evidence, state or
  notes does not invalidate a verify; editing code does.

## Middle loop: review and fix rounds
- **Fresh context.** The reviewer sees the criteria and the tree, never the build conversation. It cannot be
  talked into the builder's framing because it never hears it.
- **Bound to a tree.** The report starts with `Reviewed tree: <fp>`. A tick is allowed only when that equals the
  current fingerprint, so any edit after review needs a fix round.
- **Plan-blind hunting.** For risky work, the defect hunter gets no plan at all, only the diff, and Codex gives
  an independent read-only opinion. Their findings count only when reproduced.
- **Fix rounds are bounded.** Three rounds without approval means the approach or the criteria are wrong: stop
  and ask.

## Outer loop: feedback
- **MISTAKES.md** records the wrong assumption, not just the symptom.
- **PREVENTIONS.md** names the check that now catches it. A check that runs beats a checklist line, which beats
  a note.
- **Two-round rule.** When the same check needs word-level patches twice, the format is the problem: redesign
  the check around an exact format and write its remaining misses down as stated limits.

## Human in the loop
The human approves gates, commits, pushes, deploys and merges. The agent never does those: it prepares the exact
command and parks the item in `.ai/STATE.md ## Waiting`. In unattended mode (`.ai/.cache/unattended` exists, or
bypassPermissions) every ask becomes a deny, so nothing that needs a human slips through unprompted.

## State between sessions
Only files carry state: `STATE.md` (now, waiting, next; under 800 words), milestones, evidence, findings, ADRs and
the ledgers. A new session reads STATE first. The SessionStart hook prints it.
