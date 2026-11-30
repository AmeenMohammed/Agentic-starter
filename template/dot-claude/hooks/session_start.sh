#!/usr/bin/env bash
# SessionStart: put the project's state in front of the agent. Never fails the session.
hooks="$(cd "$(dirname "$0")" && pwd)"
root="${CLAUDE_PROJECT_DIR:-$(cd "$hooks/../.." && pwd)}"
cd "$root" 2>/dev/null || exit 0

echo "# Session start"
python3 -I "$hooks/wf.py" stamp-status 2>/dev/null || echo "Verify stamp: unknown (not a git repository yet: run scripts/setup.sh)"
python3 -I "$hooks/config_check.py" >/dev/null 2>&1 || echo "WARNING: workflow config check fails. Run: python3 -I $hooks/config_check.py"
if [ -f .ai/.cache/unattended ]; then
  echo "Mode: UNATTENDED. Every ask is denied: park the item in .ai/STATE.md ## Waiting with the exact action."
fi
if [ -f .ai/STATE.md ]; then
  echo
  cat .ai/STATE.md
fi
echo
echo "Before building: .ai/CHECKLIST.md. Past mistakes and the checks they produced: .ai/PREVENTIONS.md."
exit 0
