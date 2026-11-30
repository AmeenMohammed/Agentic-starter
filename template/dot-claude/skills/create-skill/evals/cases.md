# create-skill evals

## Should trigger
1. "We keep writing database migrations by hand and forgetting the down step. Make a skill for it."
2. "The release-notes skill fired when I asked for a commit message. Fix it."
3. "Install this skill from github.com/example/skills into the project."

## Should not trigger
1. "Add a /deploy command." (a command, not a skill)
2. "Remember that the staging database is read-only." (project knowledge: `.ai/` or an ADR)

## Expected output for case 3
Every file of the third-party skill read and listed; any refusal reason named (binary download, telemetry, hooks,
no license); if it is accepted, a `skills-lock.json` entry with source, ref, license and a sha256 per file, an
APPROVALS row naming `.claude/skills/<name>/`, and `skills_check.py` passing.
