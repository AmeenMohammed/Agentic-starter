#!/usr/bin/env python3
"""Checks a task's evidence file. Formats are exact (docs/FORMATS.md); near misses are errors, not guesses.

CLI: evidence.py <evidence-file> <task> [--for-tick | --consistent]
  (default)     the latest review section is well formed; prints its verdict
  --for-tick    the task may be ticked on the current tree
  --consistent  the evidence supports a tick on some verified tree (pre-commit, when the tree has moved on since)
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wf  # noqa: E402

START, END = "<!-- reviewer-report:start -->", "<!-- reviewer-report:end -->"
PASS_RE = re.compile(r"^RESULT: PASS — stamped tree ([0-9a-f]{40})$")
VERDICT_RE = re.compile(r"^Verdict: (APPROVED WITH CHANGES|APPROVED|REJECTED)$")
TREE_RE = re.compile(r"^Reviewed tree: ([0-9a-f]{40})$")
HEAD_RE = re.compile(r"^## (T\d+) (proof|review|fix round (\d+))\s*$")
PARKED_RE = re.compile(r"^Parked: P\d+ NOT RUN — \S")
# A task line in a milestone. Loose on purpose: a near-miss tick (`* [x]`, `- [x]  T1`, `- [x] **T1**`) is still a
# tick and still needs evidence.
TASK_RE = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s+(?:\*\*|__)?(T\d+)\b")


def is_milestone(rel):
    return bool(re.fullmatch(r"\.ai/milestones/[^/]+\.md", rel, re.I)) and os.path.basename(rel).upper() != "TEMPLATE.MD"


def tasks(text):
    return {m.group(2): m.group(1) for m in map(TASK_RE.match, (text or "").splitlines()) if m}


def sections(text):
    """[(task, kind, round, lines)] in file order; kind is None for any other `## ` section."""
    out, cur = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            m = HEAD_RE.match(line)
            if m:
                kind = "fix" if m.group(3) else m.group(2)
                cur = (m.group(1), kind, int(m.group(3) or 0), [])
            else:
                cur = (None, None, 0, [])
            out.append(cur)
        elif cur is not None:
            cur[3].append(line)
    return out


def report(lines):
    """(report lines, errors) for one review section."""
    starts = [i for i, l in enumerate(lines) if l.strip() == START]
    ends = [i for i, l in enumerate(lines) if l.strip() == END]
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        return None, [f"needs exactly one marked reviewer report ({START} ... {END}); "
                      f"found {len(starts)} start and {len(ends)} end markers"]
    body = lines[starts[0] + 1:ends[0]]
    errs = []
    verdicts = [l for l in body if l.startswith("Verdict:")]
    if not verdicts or not VERDICT_RE.match(verdicts[0].rstrip()):
        errs.append("the report's first `Verdict:` line must be exactly `Verdict: APPROVED`, "
                    "`Verdict: APPROVED WITH CHANGES` or `Verdict: REJECTED`")
    trees = [l for l in body if l.startswith("Reviewed tree:")]
    if not trees or not TREE_RE.match(trees[0].rstrip()):
        errs.append("the report needs a `Reviewed tree: <40-hex fingerprint>` line")
    return body, errs


def check(path, task, mode, root, text=None):
    """`text` replaces reading `path` (pre-commit passes the staged copy)."""
    if text is None:
        try:
            text = open(path, encoding="utf-8").read()
        except OSError:
            return [f"{os.path.relpath(path, root)} is missing: create it from .ai/evidence/TEMPLATE.md"], None
    secs = sections(text)
    errs = []
    for t, kind, _r, lines in secs:
        if kind not in ("review", "fix") and any(l.strip() in (START, END) for l in lines):
            errs.append("reviewer-report markers outside a `## T<k> review` / `## T<k> fix round <r>` section")
            break
    mine = [s for s in secs if s[0] == task]
    reviews = [s for s in mine if s[1] in ("review", "fix")]
    if not reviews:
        return errs + [f"no `## {task} review` section yet: run /review"], None
    keys = [(0 if s[1] == "review" else s[2]) for s in reviews]
    if len(set(keys)) != len(keys):
        errs.append(f"{task} has two review sections with the same round number")
    latest = reviews[keys.index(max(keys))]
    body, rerrs = report(latest[3])
    errs += [f"{task} latest review: {e}" for e in rerrs]
    if body is None or rerrs:
        return errs, None
    verdict = VERDICT_RE.match([l for l in body if l.startswith("Verdict:")][0].rstrip()).group(1)
    tree = TREE_RE.match([l for l in body if l.startswith("Reviewed tree:")][0].rstrip()).group(1)
    info = (verdict, tree)
    if mode is None:
        return errs, info

    proof_text = "\n".join(l for s in mine if s[1] == "proof" for l in s[3])
    proof = re.sub(r"<!--.*?-->", "", proof_text, flags=re.S).splitlines()  # the template's guidance comments
    passes = {m.group(1) for m in (PASS_RE.match(l.rstrip()) for l in proof) if m}
    if any("NOT RUN" in l for l in proof):
        errs.append(f"`## {task} proof` records a check as NOT RUN: a parked check blocks the tick")
    if verdict == "REJECTED":
        errs.append(f"{task}'s latest review is REJECTED: fix the findings and run a fix round")
    if any(PARKED_RE.match(l) for l in body):
        errs.append(f"{task}'s latest review parks a check (`Parked: ... NOT RUN`): it blocks the tick")
    if mode == "tick":
        fp = wf.fingerprint(root)
        if not fp or wf.stamp(root) != fp:
            errs.append("verify has not passed on the current tree: run `bash scripts/verify.sh`")
        if fp not in passes:
            errs.append(f"`## {task} proof` needs the exact line `RESULT: PASS — stamped tree {fp}` from verify")
        if tree != fp:
            errs.append(f"the latest review covered tree {tree[:12]}, but the tree is now {(fp or '?')[:12]}: "
                        "changes after a review need a fix round")
    else:
        if tree not in passes:
            errs.append(f"the reviewed tree {tree[:12]} has no matching `RESULT: PASS` line in `## {task} proof`")
    return errs, info


def main(argv):
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    root = wf.repo_root()
    mode = "tick" if "--for-tick" in argv else "consistent" if "--consistent" in argv else None
    path = argv[1] if os.path.isabs(argv[1]) else os.path.join(root, argv[1])
    errs, info = check(path, argv[2], mode, root)
    if info:
        print(f"Verdict: {info[0]} · Reviewed tree: {info[1]}")
    for e in errs:
        print(e, file=sys.stderr)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
