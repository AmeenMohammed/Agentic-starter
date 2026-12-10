#!/usr/bin/env bash
# UserPromptSubmit: keep macOS from idle-sleeping after a prompt, so the agent's work is not cut off. Idle sleep drops
# the network, and a session dies on connection errors once its retries run out. One `caffeinate` per session,
# replaced on every prompt. The hold lasts 4 h from the prompt, not until the turn ends, so a session left waiting
# for the human lets the Mac sleep after that. Closing the lid on battery still sleeps.
# SessionEnd (--release): stops this session's hold.
# Off with WF_KEEP_AWAKE=0. A no-op where `caffeinate` does not exist (Linux, Windows).
# Prints nothing (UserPromptSubmit output is added to the prompt) and always exits 0: it never blocks a prompt.
input="$(cat 2>/dev/null)"
[ "${WF_KEEP_AWAKE:-1}" = "0" ] && exit 0
root="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/../.." 2>/dev/null && pwd)}"
[ -n "$root" ] || exit 0
sid="$(printf '%s' "$input" | python3 -I -c '
import json, sys
try:
    print(json.load(sys.stdin).get("session_id") or "default")
except Exception:
    print("default")' 2>/dev/null | tr -cd 'A-Za-z0-9-')"
dir="$root/.ai/.cache"
pidfile="$dir/keep-awake-${sid:-default}.pid"
if [ -f "$pidfile" ]; then
  old="$(cat "$pidfile" 2>/dev/null)"
  case "$old" in
    ''|*[!0-9]*) ;;
    # Only this hook's own hold is stopped: the pid may have been reused by another process since.
    *) ps -p "$old" -o command= 2>/dev/null | grep -q 'caffeinate -i -t 14400' && kill "$old" 2>/dev/null ;;
  esac
  rm -f "$pidfile" 2>/dev/null
fi
[ "${1:-}" = "--release" ] && exit 0
command -v caffeinate >/dev/null 2>&1 || exit 0
mkdir -p "$dir" 2>/dev/null || exit 0
nohup caffeinate -i -t 14400 >/dev/null 2>&1 &
echo $! > "$pidfile" 2>/dev/null
disown 2>/dev/null
exit 0
