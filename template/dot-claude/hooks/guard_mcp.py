#!/usr/bin/env python3
"""PreToolUse guard for MCP tools. MCP calls never pass through the Bash guard, so a tool whose name carries a
write verb is denied unless policy.json `mcp_allow` names it. Read tools pass."""
import fnmatch
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wf  # noqa: E402

wf.fail_closed()


def main():
    event = wf.read_event()
    name = event.get("tool_name", "")
    pol = wf.policy()
    if any(fnmatch.fnmatchcase(name, p) for p in pol["mcp_allow"]):
        sys.exit(0)
    parts = name.split("__", 2)
    tool = parts[2] if len(parts) == 3 else name
    words = [w.lower() for w in re.split(r"[_\-.\s]+|(?<=[a-z])(?=[A-Z])", tool) if w]
    hits = sorted(set(words) & set(pol["mcp_write_words"]))
    if hits:
        wf.emit(event, "deny", f"`{name}` looks like a write to an outside system ({', '.join(hits)}). The human runs "
                               "it, or approves adding it to `mcp_allow` in .claude/hooks/policy.json (skill "
                               "guard-change). Park it in .ai/STATE.md `## Waiting` with the exact call.")
    sys.exit(0)


if __name__ == "__main__":
    main()
