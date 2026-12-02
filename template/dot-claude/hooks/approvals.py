#!/usr/bin/env python3
"""Commit-time checks run by .githooks/pre-commit.

CLI: approvals.py staged | ledgers | ticks
  staged   every staged gated path (both sides of a rename) is covered by an APPROVALS row added in this commit;
           no secret or hard path is staged; no added line holds a token in a known format (policy
           `secret_tokens`); prints the added rows for the human
  ledgers  append-only files keep every earlier line: HEAD -> staged -> working copy
  ticks    every task ticked in this commit has consistent evidence

Row format: | YYYY-MM-DD | <gate> | <what, with `backticked/paths`> | <the human's words> |
A path covers itself exactly; a directory row (`dir/sub/`, at least two levels deep) covers what is under it.
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evidence  # noqa: E402
import wf  # noqa: E402

LEDGER = ".ai/APPROVALS.md"


def show(root, spec):
    out = wf.git(root, "show", spec)
    return out.stdout if out.returncode == 0 else None


def cells(line):
    s = line.strip()
    if not (s.startswith("|") and s.endswith("|") and not s.endswith("\\|")):
        return None
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)[1:-1]]


def parse_row(line):
    """(date, gate, paths, words) or an error string; None for lines that are not table rows."""
    cs = cells(line)
    if cs is None:
        return None
    if all(re.fullmatch(r":?-{3,}:?", c) for c in cs) or (cs and cs[0].lower() == "date"):
        return None
    if len(cs) != 4:
        return f"needs exactly 4 cells (found {len(cs)}): {line.strip()}"
    date, gate, what, words = cs
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return f"first cell must be a YYYY-MM-DD date: {line.strip()}"
    if not gate or not words or re.fullmatch(r"<.*>|tbd|todo|-", words, re.I):
        return f"gate and the human's words must be filled in: {line.strip()}"
    paths = [re.sub(r":\d+(-\d+)?$", "", p.strip()) for p in re.findall(r"`([^`]+)`", what)]
    if not paths:
        return f"the 'what' cell names no `backticked` path: {line.strip()}"
    return date, gate, paths, words


def covers(row_path, path):
    if row_path.endswith("/"):
        return row_path.count("/") >= 2 and path.startswith(row_path)
    return row_path == path


def added_lines(old, new):
    old_lines, new_lines = (old or "").splitlines(), (new or "").splitlines()
    return new_lines[len(old_lines):] if new_lines[:len(old_lines)] == old_lines else new_lines


def token_hits(root, pol):
    """Added lines in the staged diff that hold a token in a known exact format. Names the file, line and kind,
    never the value, so the error output does not spread the secret further."""
    # Fixed prefixes override the user's diff.noprefix / diff.mnemonicPrefix; --text diffs binary files too.
    out = subprocess.run(["git", "-C", root, "-c", "core.quotePath=false", "diff", "--cached", "-U0", "--no-color",
                          "--no-ext-diff", "--no-textconv", "--text", "--no-relative", "--src-prefix=a/",
                          "--dst-prefix=b/", "-M"], capture_output=True)
    if out.returncode != 0:
        return [f"could not read the staged diff to scan for tokens: {out.stderr.decode('utf-8', 'replace')[:200]}"]
    rules = [(t["name"], re.compile(t["match"])) for t in pol.get("secret_tokens", [])]
    errs, path, line, in_hunk = [], "?", 0, False
    # Split on newlines only: str.splitlines() would also break at U+2028 and similar inside file content.
    for l in out.stdout.decode("utf-8", "replace").split("\n"):
        if l.startswith("diff --git "):
            path, in_hunk = "?", False
        elif not in_hunk and l.startswith("+++ "):
            path = diff_path(l[4:])
        elif l.startswith("@@"):
            m = re.match(r"@@ -\S+ \+(\d+)", l)
            line, in_hunk = (int(m.group(1)) if m else 0), True
        elif in_hunk and l.startswith("+"):
            hit = next((name for name, rx in rules if rx.search(l[1:])), None)
            if hit:
                errs.append(f"`{path}:{line}` adds what looks like a {hit}. Remove it, load it from the environment, "
                            "and rotate the key if it was real. (A false match: the human commits it themselves.)")
            line += 1
    return errs


def diff_path(field):
    """The path in a `+++ b/<path>` header. Git C-quotes a path holding `"`, `\\` or control characters, and ends
    a path holding a space with a tab."""
    if field.startswith('"') and field.endswith('"'):
        # With core.quotePath=false only ASCII control characters are octal; other text stays as it is.
        field = re.sub(r'\\([0-7]{3}|.)', lambda m: chr(int(m.group(1), 8)) if len(m.group(1)) == 3 else
                       {"t": "\t", "n": "\n", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}.get(
                           m.group(1), m.group(1)), field[1:-1])
    else:
        field = field.rstrip("\t")
    return field[2:] if field.startswith("b/") else field


def staged(root, pol):
    out = wf.git(root, "diff", "--cached", "--name-status", "-M", "-z")
    fields = [f for f in out.stdout.split("\0") if f]
    paths, removed, i = set(), set(), 0
    while i < len(fields):
        status = fields[i]
        n = 2 if status[0] in "RC" else 1
        paths.update(fields[i + 1:i + 1 + n])
        if status[0] in "DR":
            removed.add(fields[i + 1])  # a deletion, or the old side of a rename
        i += 1 + n
    errs, rows = [], []
    for line in added_lines(show(root, f"HEAD:{LEDGER}"), show(root, f":{LEDGER}")):
        parsed = parse_row(line)
        if isinstance(parsed, str):
            errs.append(f"{LEDGER}: {parsed}")
        elif parsed:
            rows.append((line.strip(), parsed))
    for p in sorted(paths):
        cls = wf.classify(p, pol)
        if cls in ("hard", "secret") and p not in removed:
            errs.append(f"`{p}` must never be committed ({cls} path). Unstage it: git restore --staged -- {p}")
        elif cls == "gated" and not any(covers(rp, p) for _l, r in rows for rp in r[2]):
            errs.append(f"`{p}` is workflow configuration: add a row to {LEDGER} in this commit naming `{p}` "
                        "(or its directory, two levels deep) with the human's words")
    errs += token_hits(root, pol)
    if rows:
        print("Approval rows in this commit:")
        for line, _r in rows:
            print("  " + line)
    return errs


def prefix_ok(old, new):
    if old is None:
        return True
    if new is None:
        return False
    a, b = old.splitlines(), new.splitlines()
    return b[:len(a)] == a


def ledgers(root, pol):
    errs = []
    for rel in pol["append_only"]:
        head, idx = show(root, f"HEAD:{rel}"), show(root, f":{rel}")
        try:
            work = open(os.path.join(root, rel), encoding="utf-8").read()
        except OSError:
            work = None
        if not prefix_ok(head, idx):
            errs.append(f"`{rel}` is append-only: the staged copy changes or drops a committed line")
        elif not prefix_ok(idx, work):
            errs.append(f"`{rel}` is append-only: the working copy changes or drops a staged line")
    return errs


def ticks(root):
    """Checks the staged milestone against the staged evidence: what is committed must hold up on its own."""
    errs, staged_fp = [], None
    out = wf.git(root, "diff", "--cached", "--name-only", "-z")
    for rel in [p for p in out.stdout.split("\0") if p and evidence.is_milestone(p)]:
        before = evidence.tasks(show(root, f"HEAD:{rel}"))
        for task, mark in evidence.tasks(show(root, f":{rel}")).items():
            if mark in "xX" and before.get(task, " ") == " ":
                ev_rel = f".ai/evidence/{os.path.basename(rel)}"
                text = show(root, f":{ev_rel}")
                if text is None:
                    errs.append(f"{rel} {task} ticked: {ev_rel} is not staged; stage the evidence with the tick")
                    continue
                e, info = evidence.check(os.path.join(root, ev_rel), task, "consistent", root, text=text)
                staged_fp = staged_fp or wf.index_fingerprint(root)
                if info and not e and info[1] != staged_fp:
                    e = [f"the review covered tree {info[1][:12]}, but the staged tree is {(staged_fp or '?')[:12]}: "
                         "a change after the review needs a fix round before this commit"]
                errs += [f"{rel} {task} ticked: {x}" for x in e]
    return errs


def main(argv):
    root, pol = wf.repo_root(), wf.policy()
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd not in ("staged", "ledgers", "ticks"):
        print(__doc__, file=sys.stderr)
        return 2
    errs = staged(root, pol) if cmd == "staged" else ledgers(root, pol) if cmd == "ledgers" else ticks(root)
    for e in errs:
        print(e, file=sys.stderr)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
