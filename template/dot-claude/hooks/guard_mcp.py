#!/usr/bin/env python3
"""PreToolUse guard for MCP tools. MCP calls never pass through the Bash guard, and a connector can act as the human
on a real account, so an MCP tool is unknown until its name proves it reads:

1. Any string in its input is a GraphQL mutation: deny (`mcp_allow` included).
2. `mcp_allow` in policy.json names it: allow.
3. A word of its name is a write word (`mcp_write_words`): deny.
4. Its name starts with a read verb (`mcp_read_verbs`: get, list, search ...): allow. Only the first word counts: a
   noun later in the name proves nothing (`certify_query` writes; `get_network_request` reads). `query` is not a
   read verb: database servers run any SQL through a tool named `query`.
5. Anything else: ask. A tool the server adds later is unknown, not trusted.

An ask becomes a deny when nobody would see the prompt (bypassPermissions or unattended mode, `wf.emit`)."""
import fnmatch
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wf  # noqa: E402

wf.fail_closed()

# A GraphQL mutation operation anywhere in a string: the keyword, an optional name, variables and directives, then
# its selection set, with GraphQL's ignored tokens (whitespace, commas, a byte-order mark, `#` comments ending at
# \n or \r) allowed between them. Searched, not anchored: a mutation can follow a fragment or a query, or sit inside
# JSON or script text. The word alone ("mutation testing") is not one.
_IGN = r"(?:[\s,\ufeff]|#[^\n\r]*)*"
MUTATION_RE = re.compile(r"(?<![\w$])mutation" + _IGN + r"(?:[A-Za-z_]\w*" + _IGN + r")?(?:\([^)]*\)" + _IGN
                         + r")?(?:@\w+" + _IGN + r"(?:\([^)]*\)" + _IGN + r")?)*\{")
HOW = ("The human runs it, or approves adding it to `mcp_allow` in .claude/hooks/policy.json (skill guard-change). "
       "Park it in .ai/STATE.md `## Waiting` with the exact call.")


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def main():
    event = wf.read_event()
    name = event.get("tool_name")
    if not isinstance(name, str) or not name:
        wf.emit(event, "deny", "MCP call without a tool name: denied, because it cannot be judged.")
    if any(MUTATION_RE.search(s) for s in strings(event.get("tool_input"))):
        wf.emit(event, "deny", f"`{name}` is called with a GraphQL mutation: a write to an outside system. The human "
                               "runs it.")
    pol = wf.policy()
    if any(fnmatch.fnmatchcase(name, p) for p in pol["mcp_allow"]):
        sys.exit(0)
    parts = name.split("__", 2)
    tool = parts[2] if len(parts) == 3 else name
    words = [w.lower() for w in re.split(r"[_\-.\s]+|(?<=[a-z0-9])(?=[A-Z])", tool) if w]
    writes = sorted(set(words) & set(pol["mcp_write_words"]))
    if writes:
        wf.emit(event, "deny", f"`{name}` looks like a write to an outside system ({', '.join(writes)}). {HOW}")
    if words and words[0] in pol["mcp_read_verbs"]:
        sys.exit(0)
    wf.emit(event, "ask", f"`{name}` does not start with a read verb, so it may change something. {HOW}")


if __name__ == "__main__":
    main()
