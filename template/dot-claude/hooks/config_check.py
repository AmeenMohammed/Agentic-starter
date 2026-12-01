#!/usr/bin/env python3
"""Checks that the workflow is actually wired: a guard that is not registered protects nothing.

- settings.json parses and registers every required hook on the right event and matcher, with the exact command
- permissions.deny holds every rule in policy.json `required_deny`; no settings file disables hooks
- every hook script exists; .githooks/pre-commit, commit-msg and pre-push exist and are executable
- `.ai/` is tracked by git and `.ai/.cache/` is ignored; core.hooksPath is `.githooks`
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wf  # noqa: E402

GUARD = 'python3 -I "$CLAUDE_PROJECT_DIR/.claude/hooks/{}" || exit 2'  # exit 2 blocks even when the guard cannot start
REQUIRED = [
    ("SessionStart", None, "session_start.sh", 'bash "$CLAUDE_PROJECT_DIR/.claude/hooks/session_start.sh"'),
    ("PreToolUse", "Bash", "guard_bash.py", GUARD.format("guard_bash.py")),
    ("PreToolUse", "Edit|Write|MultiEdit|NotebookEdit", "guard_files.py", GUARD.format("guard_files.py")),
    ("PreToolUse", "Read|Grep", "guard_files.py", GUARD.format("guard_files.py")),
    ("PreToolUse", "mcp__.*", "guard_mcp.py", GUARD.format("guard_mcp.py")),
    ("Stop", None, "stop_check.py", 'python3 -I "$CLAUDE_PROJECT_DIR/.claude/hooks/stop_check.py"'),
]


def load(path, errs):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except ValueError as e:
        errs.append(f"{os.path.basename(path)} is not valid JSON ({e}): Claude Code would run with no hooks at all")
        return None


def main():
    root = wf.repo_root()
    cdir = wf.claude_dir(root)
    errs = []
    try:
        pol = wf.policy()
    except (OSError, ValueError) as e:
        print(f"policy.json unreadable: {e}", file=sys.stderr)
        return 1
    settings = load(os.path.join(cdir, "settings.json"), errs)
    if settings is None and not errs:
        errs.append("settings.json is missing")
    for name in ("settings.json", "settings.local.json"):
        data = load(os.path.join(cdir, name), errs) if name != "settings.json" else settings
        if isinstance(data, dict) and data.get("disableAllHooks"):
            errs.append(f"{name} sets disableAllHooks: every guard is off")
    if isinstance(settings, dict):
        hooks = settings.get("hooks") or {}
        for event, matcher, script, command in REQUIRED:
            groups = hooks.get(event) or []
            ok = any((matcher is None or g.get("matcher") == matcher)
                     and any(h.get("type") == "command" and h.get("command") == command for h in g.get("hooks") or [])
                     for g in groups)
            if not ok:
                errs.append(f"settings.json does not register {script} on {event}"
                            + (f" with matcher `{matcher}`" if matcher else "") + f" as exactly `{command}`")
            if not os.path.isfile(os.path.join(cdir, "hooks", script)):
                errs.append(f"hook script {script} is missing")
        deny = set((settings.get("permissions") or {}).get("deny") or [])
        for rule in pol["required_deny"]:
            if rule not in deny:
                errs.append(f"permissions.deny is missing `{rule}`")
    for name in ("pre-commit", "commit-msg", "pre-push"):
        p = os.path.join(root, ".githooks", name)
        if not os.path.isfile(p):
            errs.append(f".githooks/{name} is missing")
        elif not os.access(p, os.X_OK):
            errs.append(f".githooks/{name} is not executable (chmod +x; git skips it silently)")
    if wf.git(root, "rev-parse", "--git-dir").returncode == 0:
        if wf.git(root, "check-ignore", "-q", "--no-index", ".ai/STATE.md").returncode == 0:
            errs.append(".ai/ is gitignored: state, plans and ledgers must be tracked")
        for rel in (os.path.relpath(os.path.join(cdir, "settings.json"), root), ".githooks/pre-commit"):
            if wf.git(root, "check-ignore", "-q", "--no-index", rel).returncode == 0:
                errs.append(f"{rel} is gitignored: the guards and git hooks must be committed, or a clone runs without them")
        if wf.git(root, "check-ignore", "-q", ".ai/.cache/verify.json").returncode != 0:
            errs.append(".ai/.cache/ is not gitignored: the verify stamp must stay local")
        hp = wf.git(root, "config", "--get", "core.hooksPath").stdout.strip()
        if hp != ".githooks":
            errs.append(f"core.hooksPath is `{hp or 'unset'}`, not `.githooks`: run scripts/setup.sh")
    for e in errs:
        print(e, file=sys.stderr)
    if not errs:
        print("workflow config: ok")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
