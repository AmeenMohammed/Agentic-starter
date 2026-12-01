---
name: create-skill
description: Write a new project skill under .claude/skills/, fix one that gave a wrong or weak result, or adopt a third-party skill safely. Use when the same kind of work has come up twice with no skill for it, or a skill fired on the wrong request or missed a case.
---

# Create or fix a skill

A skill is a procedure the agent loads only when the work matches. It earns its place by doing something better
than the agent would without it. Skills live in `.claude/skills/<name>/SKILL.md`; changing one is gate 5.

## When
- The same kind of task has come up at least twice, and the second time repeated work or mistakes from the first.
- An existing skill fired on the wrong request, missed a case or gave a wrong result: fix it, do not add a second.

## How
1. **Admission test.** Write down two real past requests the skill would have handled, and what went wrong without
   it. If you cannot, do not write the skill: add a CHECKLIST line instead.
   **Baseline**, before any skill file exists: give one of those requests to a fresh subagent and record what went
   wrong; it goes in `evals/cases.md` in step 3. When fixing a skill, the request it failed on is the baseline.
2. **Shape.** `SKILL.md` starts with frontmatter (`name` equals the folder, and a `description` saying *when* to
   use it, with the words a request would contain). Then four sections:
   - `## When`: the triggers;
   - `## How`: numbered steps, each with the exact tool, input, and the check that shows the step worked;
   - `## Not for`: the near misses that belong elsewhere;
   - `## Refuses` (optional): what it will not do even when asked.
   Keep it under about 600 words; move reference material to files beside it and link them.
3. **Evals.** Add `evals/cases.md` with at least three requests that should trigger the skill, two that should
   not, and for one triggering case the expected output. Read them back against the description: would the
   right ones fire?
   **After.** Run the step 1 baseline request again with the skill in place and record the difference beside the
   baseline. No difference: the skill is not earning its place; remove it.
4. **Check.** `bash scripts/verify.sh` runs `skills_check.py`, which enforces the frontmatter and sections.
5. **Approval.** It is gate 5: ask the human, add the `.ai/APPROVALS.md` row naming
   `.claude/skills/<name>/` in the same commit.

### Adopting a third-party skill
1. Read every file before installing it. Refuse a skill that downloads or runs binaries, pipes a download into a
   shell, sends telemetry or analytics, registers hooks or runs on session start, or has no license.
2. Copy it in at a fixed commit or version, keep its LICENSE file, and pin it in `skills-lock.json`:
   `{"skills": {"<name>": {"source": "<url>", "ref": "<commit or version>", "license": "LICENSE",
   "files": {"SKILL.md": "<sha256>", ...}}}}` (`shasum -a 256 <file>`).
3. `skills_check.py` then fails on any changed, added or missing file, so an upstream update is a deliberate,
   reviewed re-pin.

## Not for
- Slash commands (`.claude/commands/`), agents (`.claude/agents/`) or hooks: different files, same gate.
- Knowledge about this one project (put it in `.ai/` or an ADR).
- A one-off task: write the steps in the milestone instead.

## Refuses
- Installing a third-party skill without reading every file and pinning hashes.
