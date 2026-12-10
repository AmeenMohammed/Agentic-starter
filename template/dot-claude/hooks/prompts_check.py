#!/usr/bin/env python3
"""Checks the prompt files the agent loads: they stay inside their word caps, and every repo path they name exists.

- Word caps (`prompt_word_caps` in policy.json): CLAUDE.md and AGENTS.md by name, and every file in
  `.claude/commands/`, `.claude/agents/` and each local skill's SKILL.md by kind. Pinned third-party skills are
  judged by `skills_check`, not here. A cap is raised in policy.json (gate 5), never worked around by moving text into
  a file nothing names.
- Named paths: a backticked path under `.claude/`, `.githooks/`, `docs/`, `scripts/` or `tests/` in those files or
  in `docs/workflow/` must exist. A pointer to a missing file loads nothing, and the agent improvises instead.
  Tokens holding a placeholder or glob (`<`, `*`, `{`, `$`, ...) are templates, not paths.
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wf  # noqa: E402

PREFIXES = (".claude/", ".githooks/", "docs/", "scripts/", "tests/")
TOKEN_RE = re.compile(r"`([^`\s]+)`")
TEMPLATE_CHARS = set("<>*?[]{}$|")


def pinned_skills(root):
    try:
        with open(os.path.join(root, "skills-lock.json"), encoding="utf-8") as f:
            return set((json.load(f).get("skills") or {}).keys())
    except (OSError, ValueError):
        return set()


def prompt_files(root, cdir):
    """[(path, kind)] for every file the caps cover."""
    out = [(os.path.join(root, n), n) for n in ("CLAUDE.md", "AGENTS.md") if os.path.isfile(os.path.join(root, n))]
    for kind in ("commands", "agents"):
        out += [(p, kind) for p in sorted(glob.glob(os.path.join(cdir, kind, "*.md")))]
    pinned = pinned_skills(root)
    for p in sorted(glob.glob(os.path.join(cdir, "skills", "*", "SKILL.md"))):
        if os.path.basename(os.path.dirname(p)) not in pinned:
            out.append((p, "skills"))
    return out


def named_paths(text):
    for token in TOKEN_RE.findall(text):
        token = re.sub(r"(#.*|:\d+(-\d+)?)$", "", token.rstrip(".,;:)"))
        if token.startswith(PREFIXES) and not TEMPLATE_CHARS & set(token):
            yield token


def main():
    root = wf.repo_root()
    cdir = wf.claude_dir(root)
    caps = wf.policy()["prompt_word_caps"]
    errs = []
    files = prompt_files(root, cdir)
    for path, kind in files:
        rel = os.path.relpath(path, root)
        words = len(open(path, encoding="utf-8").read().split())
        if words > caps[kind]:
            errs.append(f"{rel} has {words} words (cap {caps[kind]} for {kind}): move a conditional procedure into "
                        "a file this one names, or raise the cap in policy.json (gate 5)")
    sources = [p for p, _ in files] + sorted(glob.glob(os.path.join(root, "docs", "workflow", "*.md")))
    for path in sources:
        rel = os.path.relpath(path, root)
        for named in sorted(set(named_paths(open(path, encoding="utf-8").read()))):
            target = os.path.join(cdir, named[len(".claude/"):]) if named.startswith(".claude/") else os.path.join(root, named)
            if not os.path.exists(target):
                errs.append(f"{rel} names `{named}`, which does not exist")
    for e in errs:
        print(e, file=sys.stderr)
    if not errs:
        print(f"prompts: ok ({len(files)} files within their caps)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
