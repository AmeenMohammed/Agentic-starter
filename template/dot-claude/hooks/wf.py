#!/usr/bin/env python3
"""Shared workflow library for the hooks and scripts: policy, repo-relative paths, hook decisions, the tree
fingerprint and the verify stamp.

CLI: wf.py fingerprint | check-stamp [--staged] | stamp-status | check-state | changed-files
"""
import fnmatch
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def repo_root():
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    return os.path.realpath(env if env else os.path.dirname(os.path.dirname(HERE)))


def claude_dir(root):
    """`.claude` in a project; `dot-claude` in the inert starter template."""
    live = os.path.join(root, ".claude")
    return live if os.path.isdir(live) else os.path.join(root, "dot-claude")


def policy():
    with open(os.path.join(HERE, "policy.json"), encoding="utf-8") as f:
        return json.load(f)


def rel_path(path, root, cwd=None):
    """Repo-relative path ('' for the root itself), or None when the path is outside the repo."""
    if not path:
        return None
    path = os.path.expanduser(path)
    full = os.path.realpath(path if os.path.isabs(path) else os.path.join(cwd or root, path))
    # Compared without case: on the default macOS file system `/Users/x/PROJ` is the same directory as `/Users/x/proj`.
    if full.lower() == root.lower():
        return ""
    if full.lower().startswith(root.lower() + os.sep):
        return full[len(root) + 1:]
    return None


WORKTREE_RE = re.compile(r"\.worktrees/[^/]+(?:/|$)", re.I)


def checkout_rel(rel):
    """A path inside `.worktrees/<name>/` relative to that checkout: the same rules hold there as at the root."""
    m = WORKTREE_RE.match(rel or "")
    return rel[m.end():] if m else rel


def match(rel, patterns):
    """The first pattern covering rel. `dir/` covers everything under it, a pattern with a wildcard matches the
    file name, `**/name` matches that exact file name at any depth, anything else is an exact path.
    Case-insensitive, as on the default macOS file system."""
    r = checkout_rel(rel).lower()
    for p in patterns:
        q = p.lower()
        if q.startswith("**/"):
            if os.path.basename(r) == q[3:]:
                return p
        elif q.endswith("/"):
            if r == q[:-1] or r.startswith(q):
                return p
        elif any(c in q for c in "*?["):
            if fnmatch.fnmatchcase(os.path.basename(r), q):
                return p
        elif r == q:
            return p
    return None


def is_secret(rel, pol):
    """Secret names match at any depth: `apps/web/.env` is as secret as `.env`."""
    name = os.path.basename(rel.rstrip("/"))
    hit = match(rel, pol["secrets"]) or match(name, pol["secrets"])
    return bool(hit) and not (match(rel, pol["secret_ok"]) or match(name, pol["secret_ok"]))


def classify(rel, pol):
    """'hard' | 'secret' | 'gated' | None for a repo-relative path."""
    if rel is None:
        return None
    if match(rel, pol["hard"]):
        return "hard"
    if is_secret(rel, pol):
        return "secret"
    if match(rel, pol["gated"]):
        return "gated"
    return None


def user_safety_path(full):
    """The user's own Claude Code settings and hooks (`~/.claude`) and global git config (`~/.gitconfig`,
    `$XDG_CONFIG_HOME/git/`), which no agent edits by any route: a global git config can set core.hooksPath, an
    include or an alias for every repository."""
    # Compared without case: on the default macOS file system `~/.GITCONFIG` is the same file as `~/.gitconfig`.
    home = os.path.realpath(os.path.expanduser("~/.claude")).lower()
    f = os.path.realpath(full).lower()
    xdg = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    gitdirs = {os.path.realpath(os.path.join(d, "git")).lower() for d in (xdg, os.path.expanduser("~/.config"))}
    return f == home or f.startswith(os.path.join(home, "hooks")) or (
        f.startswith(home + os.sep) and os.path.basename(f).startswith("settings")) or (
        f == os.path.realpath(os.path.expanduser("~/.gitconfig")).lower()) or any(
        f == d or f.startswith(d + os.sep) for d in gitdirs)


USER_SAFETY_FILES = ("~/.gitconfig", "~/.config/git/config", "~/.claude/settings.json",
                     "~/.claude/settings.local.json")


def user_safety_glob(pattern):
    """A glob such as `~/.gitconfi[g]` that names one of the user's safety files, whether or not it exists yet."""
    pat = os.path.expanduser(pattern).lower()
    return any(fnmatch.fnmatchcase(os.path.expanduser(p).lower(), pat) for p in USER_SAFETY_FILES)


def unattended(root):
    return os.path.exists(os.path.join(root, ".ai", ".cache", "unattended"))


ASK_NOTE = (" An ask cannot prompt in bypassPermissions or unattended mode, so it is denied here: park it in "
            ".ai/STATE.md `## Waiting` with the exact action for the human.")


def emit(event, decision, reason):
    """Print a PreToolUse decision and exit. An ask becomes a deny when nobody would see the prompt."""
    if decision == "ask" and (event.get("permission_mode") == "bypassPermissions" or unattended(repo_root())):
        decision, reason = "deny", reason + ASK_NOTE
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def fail_closed():
    """A crashing guard denies: exit 1 would let the tool run."""
    def hook(kind, value, _tb):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": f"Guard error ({kind.__name__}: {value}); "
                                                 "denied so a crash never allows. Fix the guard (skill guard-change)."}}))
        sys.exit(0)
    sys.excepthook = hook


def read_event():
    return json.load(sys.stdin)


def git(root, *args, env=None):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, env=env)


def fingerprint(root):
    """Tree hash of the working tree (tracked files, and untracked ones .gitignore allows), excluding .ai/ so evidence,
    state and the stamp can be written after verify without invalidating it. None outside a git repo."""
    if git(root, "rev-parse", "--git-dir").returncode != 0:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        # Seeded from the real index so a tracked file that a later .gitignore rule matches stays in the tree, as it
        # does in the staged tree; `add -A` then brings every entry up to the working copy.
        env = {**os.environ, "GIT_INDEX_FILE": copy_index(root, tmp)}
        if git(root, "add", "-A", env=env).returncode != 0:
            return None
        git(root, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ".ai", env=env)
        out = git(root, "write-tree", env=env)
        return out.stdout.strip() if out.returncode == 0 else None


def copy_index(root, tmp):
    index = os.environ.get("GIT_INDEX_FILE") or git(root, "rev-parse", "--git-path", "index").stdout.strip()
    if not os.path.isabs(index):
        index = os.path.join(root, index)
    copy = os.path.join(tmp, "index")
    if os.path.exists(index):
        with open(index, "rb") as src, open(copy, "wb") as dst:
            dst.write(src.read())
    return copy


def index_fingerprint(root):
    """Tree hash of what is staged, excluding .ai/. Equals fingerprint() when the staged tree is the verified one."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": copy_index(root, tmp)}
        git(root, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ".ai", env=env)
        out = git(root, "write-tree", env=env)
        return out.stdout.strip() if out.returncode == 0 else None


def stamp(root):
    try:
        with open(os.path.join(root, ".ai", ".cache", "verify.json"), encoding="utf-8") as f:
            data = json.load(f)
        return data.get("fingerprint") if data.get("result") == "pass" else None
    except (OSError, ValueError):
        return None


def check_state(root, pol):
    path = os.path.join(root, ".ai", "STATE.md")
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return [".ai/STATE.md is missing"]
    errs = []
    nows = len(re.findall(r"(?m)^## Now\b", text))
    if nows != 1:
        errs.append(f".ai/STATE.md needs exactly one `## Now` heading (found {nows})")
    words = len(text.split())
    if words > pol["state_word_cap"]:
        errs.append(f".ai/STATE.md has {words} words (cap {pol['state_word_cap']}); move finished detail to .ai/HISTORY.md")
    return errs


def changed_files(root):
    """The list a commit is approved from, generated so a small change cannot drop out of a hand-written summary:
    what is staged (against HEAD, or the empty tree before the first commit), then what the commit leaves out.
    None outside a git repository."""
    if git(root, "rev-parse", "--git-dir").returncode != 0:
        return None
    head = git(root, "rev-parse", "--verify", "-q", "HEAD").stdout.strip()
    # The empty tree's id depends on the repository's hash algorithm, so git computes it.
    base = head or git(root, "hash-object", "-t", "tree", "/dev/null").stdout.strip()
    staged = git(root, "-c", "core.quotePath=false", "diff", "--cached", "--name-status", "-M", base)
    unstaged = git(root, "-c", "core.quotePath=false", "diff", "--name-status")
    untracked = git(root, "-c", "core.quotePath=false", "ls-files", "--others", "--exclude-standard")
    if staged.returncode or unstaged.returncode or untracked.returncode:
        return None
    lines = staged.stdout.splitlines()
    if not lines:
        out = ["CHANGED_FILES: 0 · nothing is staged"]
    else:
        against = f"staged against HEAD {head[:12]}" if head else "first commit, against the empty tree"
        out = [f"CHANGED_FILES: {len(lines)} · {against}"] + lines
    left = unstaged.stdout.splitlines() + ["??\t" + p for p in untracked.stdout.splitlines()]
    if left:
        out += [f"NOT_STAGED: {len(left)} · left out of this commit"] + left
    return out


def main(argv):
    root = repo_root()
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "changed-files":
        # The checkout the command runs in (a worktree, say), never CLAUDE_PROJECT_DIR: that is the commit being
        # made, and outside any checkout there is no list to approve.
        top = git(os.getcwd(), "rev-parse", "--show-toplevel")
        out = changed_files(top.stdout.strip()) if top.returncode == 0 and top.stdout.strip() else None
        if out is None:
            print("not a git repository (or git failed): cannot list the change", file=sys.stderr)
            return 3
        print("\n".join(out))
        return 0
    if cmd == "fingerprint":
        fp = fingerprint(root)
        if not fp:
            print("not a git repository: cannot fingerprint the tree", file=sys.stderr)
            return 3
        print(fp)
        return 0
    if cmd in ("check-stamp", "stamp-status"):
        staged = "--staged" in argv
        fp, st = (index_fingerprint(root) if staged else fingerprint(root)), stamp(root)
        current = bool(fp) and fp == st
        if cmd == "stamp-status":
            print("Verify stamp: " + ("current" if current else "stale (the tree changed since the last pass)" if st else "none"))
            return 0
        if not current:
            if staged and st and st == fingerprint(root):
                print("verify passed on the working tree, but the staged tree differs from it (unstaged or untracked "
                      "changes outside .ai/). Stage exactly what was verified, or re-run verify.", file=sys.stderr)
            else:
                print("verify has not passed on this tree: run `bash scripts/verify.sh` first", file=sys.stderr)
            return 1
        return 0
    if cmd == "check-state":
        errs = check_state(root, policy())
        for e in errs:
            print(e, file=sys.stderr)
        return 1 if errs else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
