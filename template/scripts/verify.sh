#!/usr/bin/env bash
# The one definition of "verified". Runs the workflow checks, the workflow tests and the project's own checks on a
# fixed tree, then stamps that tree. Exit 0 pass, 1 fail, 3 not run. The last line is the RESULT line to paste.
set -uo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root" || exit 3
hooks="$root/.claude/hooks"
[ -d "$hooks" ] || hooks="$root/dot-claude/hooks"
export CLAUDE_PROJECT_DIR="$root"
py() { python3 -I "$@"; }

rm -f .ai/.cache/verify.json
mkdir -p .ai/.cache
fp_start="$(py "$hooks/wf.py" fingerprint)" || { echo "RESULT: NOT RUN — not a git repository (run scripts/setup.sh)"; exit 3; }

failed=()
not_run=""
step() {
  local name="$1"; shift
  echo "== $name"
  "$@"
  local rc=$?
  if [ "$rc" -eq 3 ]; then not_run="$name"; elif [ "$rc" -ne 0 ]; then failed+=("$name"); fi
}

step "workflow config" py "$hooks/config_check.py"
step "skills" py "$hooks/skills_check.py"
step "state" py "$hooks/wf.py" check-state
step "workflow tests" py tests/workflow/run.py
step "project checks" bash scripts/project-checks.sh

if [ -n "$not_run" ] && [ "${#failed[@]}" -eq 0 ] && ! git rev-parse -q --verify HEAD >/dev/null; then
  echo "note: project checks are not configured yet; allowed once, for the first commit only"
  not_run=""
fi

fp_end="$(py "$hooks/wf.py" fingerprint)"
if [ "$fp_start" != "$fp_end" ]; then
  failed+=("tree changed while verify ran (a check wrote files outside .ai/ or the tree was edited meanwhile)")
fi

if [ "${#failed[@]}" -gt 0 ]; then
  echo "RESULT: FAIL — $(IFS=';'; echo "${failed[*]}")"
  exit 1
fi
if [ -n "$not_run" ]; then
  echo "RESULT: NOT RUN — $not_run (see its output above)"
  exit 3
fi
py -c 'import json,sys,datetime; json.dump({"result":"pass","fingerprint":sys.argv[1],"at":datetime.datetime.now().isoformat(timespec="seconds")}, open(sys.argv[2],"w"))' \
  "$fp_end" .ai/.cache/verify.json
echo "RESULT: PASS — stamped tree $fp_end"
exit 0
