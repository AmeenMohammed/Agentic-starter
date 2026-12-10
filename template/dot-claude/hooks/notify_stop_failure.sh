#!/usr/bin/env bash
# StopFailure: the turn ended on an API error, so the session sits idle until the human acts. A desktop notification
# turns a silent stop in an unattended run into a prompt to look. The error may pass on its own (network, overload) or
# need the human (auth, billing, rate limit), so the message names it and does not promise that typing resumes.
# macOS: osascript; Linux: notify-send; elsewhere nothing. Prints nothing and always exits 0.
input="$(cat 2>/dev/null)"
fields="$(printf '%s' "$input" | python3 -I -c '
import json, os, re, sys
def clean(s, n):
    # Quotes and backslashes would break the AppleScript string; control characters break the line.
    return re.sub(r"[\"\\\x00-\x1f\x7f]", "", str(s))[:n]
try:
    ev = json.load(sys.stdin)
except Exception:
    ev = {}
ev = ev if isinstance(ev, dict) else {}
where = os.path.basename(str(ev.get("cwd") or "").rstrip("/")) or "session"
print(clean(ev.get("error") or "unknown", 80) + "\t" + clean(where, 60))' 2>/dev/null)"
[ -n "$fields" ] || fields="unknown	session"
error="${fields%%	*}"
where="${fields#*	}"
msg="Session in $where stopped on an API error ($error). Check it, then resume."
title="Claude Code session stopped"
if command -v osascript >/dev/null 2>&1; then
  osascript -e "display notification \"$msg\" with title \"$title\" sound name \"Basso\"" >/dev/null 2>&1
elif command -v notify-send >/dev/null 2>&1; then
  notify-send "$title" "$msg" >/dev/null 2>&1
fi
exit 0
