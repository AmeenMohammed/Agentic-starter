#!/usr/bin/env bash
# One-time setup, run by the human in a new project (new-project.sh calls it). Safe to run again.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"

[ -d .git ] || git init -q
current="$(git config --get core.hooksPath || true)"
if [ -n "$current" ] && [ "$current" != ".githooks" ]; then
  echo "refusing: core.hooksPath is already \`$current\` (husky or another hook manager). Setting it to .githooks" >&2
  echo "would switch those hooks off. Merge the checks by hand (docs/workflow/ADAPTING.md), then rerun." >&2
  exit 1
fi
git config core.hooksPath .githooks
chmod +x .githooks/* scripts/*.sh .claude/hooks/*.sh 2>/dev/null || true
mkdir -p .ai/.cache .ai/evidence .ai/milestones .ai/findings .ai/adr

if ! grep -q "Workflow installed from agentic-starter" .ai/APPROVALS.md 2>/dev/null; then
  printf '| %s | 5 | Workflow installed from agentic-starter: `.claude/settings.json` `.claude/hooks/` `.claude/agents/` `.claude/commands/` `.claude/skills/` `.githooks/pre-commit` `.githooks/commit-msg` `.githooks/pre-push` `CLAUDE.md` `AGENTS.md` `skills-lock.json` `scripts/verify.sh` `scripts/project-checks.sh` `scripts/setup.sh` `tests/workflow/` | ran scripts/setup.sh |\n' \
    "$(date +%F)" >> .ai/APPROVALS.md
fi

cat <<'NEXT'
Setup done. Next:
  1. Fill scripts/project-checks.sh with this project's lint/test/build commands (~15 min).
  2. bash scripts/verify.sh            -> must end with "RESULT: PASS — stamped tree ..."
  3. git add -A && git commit -m "chore: start project from agentic-starter"
  4. Open Claude Code here and run /brief.
NEXT
