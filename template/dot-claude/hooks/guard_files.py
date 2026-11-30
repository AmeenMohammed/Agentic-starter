#!/usr/bin/env python3
"""PreToolUse guard for Edit, Write, MultiEdit and NotebookEdit.

Computes the file's content after the edit and checks it: hard and secret paths are denied, append-only ledgers
must keep every earlier line, an Accepted ADR only changes its Status line to `Superseded by NNNN`, a milestone
task is ticked only with evidence (evidence.py --for-tick), and workflow files ask the human.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evidence  # noqa: E402
import wf  # noqa: E402

wf.fail_closed()

TASK_RE = re.compile(r"^\s*- \[([ xX])\] (T\d+)\b")
STATUS_RE = re.compile(r"^Status: (.+)$")


def new_content(tool, ti, old):
    if tool == "Write":
        return ti.get("content", "")
    if tool in ("Edit", "MultiEdit"):
        if old is None:
            return None
        text = old
        edits = ti.get("edits") if tool == "MultiEdit" else [ti]
        for e in edits or []:
            a, b = e.get("old_string", ""), e.get("new_string", "")
            if not a or a not in text:
                return None
            text = text.replace(a, b) if e.get("replace_all") else text.replace(a, b, 1)
        return text
    return None


def tasks(text):
    return {m.group(2): m.group(1) for m in map(TASK_RE.match, (text or "").splitlines()) if m}


def main():
    event = wf.read_event()
    tool = event.get("tool_name", "")
    ti = event.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("notebook_path") or ""
    root, pol = wf.repo_root(), wf.policy()
    full = os.path.realpath(os.path.expanduser(path if os.path.isabs(path) else os.path.join(event.get("cwd") or root, path)))
    home_claude = os.path.realpath(os.path.expanduser("~/.claude"))
    if full.startswith(home_claude + os.sep) and (os.path.basename(full).startswith("settings")
                                                  or os.sep + "hooks" + os.sep in full):
        wf.emit(event, "deny", "`~/.claude` settings and hooks are the user's own safety configuration: never edited "
                               "by an agent.")
    rel = wf.rel_path(full, root)
    if rel is None:
        sys.exit(0)
    cls = wf.classify(rel, pol)
    if cls == "hard":
        wf.emit(event, "deny", f"`{rel}` is written only by scripts/verify.sh or git itself, never by an agent.")
    if cls == "secret":
        wf.emit(event, "deny", f"`{rel}` may hold secrets: agents never read or write it. Ask the human for the "
                               "value, or edit the matching .env.example.")

    try:
        old = open(full, encoding="utf-8").read()
    except FileNotFoundError:
        old = None
    new = new_content(tool, ti, old)
    errs = []

    if wf.match(rel, pol["append_only"]):
        if new is None:
            errs.append(f"`{rel}` is append-only and this edit cannot be checked: add lines at the end with Edit")
        elif old and not new.startswith(old if old.endswith("\n") else old + "\n") and new != old:
            errs.append(f"`{rel}` is append-only: keep every existing line and add new ones at the end "
                        "(correct an old entry with a new one that refers to it)")

    if re.fullmatch(r"\.ai/adr/\d{4}-[^/]+\.md", rel) and old:
        status = next((STATUS_RE.match(l) for l in old.splitlines() if STATUS_RE.match(l)), None)
        if status and status.group(1).strip().startswith("Accepted"):
            o, n = old.splitlines(), (new or "").splitlines()
            diff = [i for i in range(max(len(o), len(n))) if (o[i:i + 1] or [None]) != (n[i:i + 1] or [None])]
            ok = (new is not None and len(o) == len(n) and len(diff) == 1 and STATUS_RE.match(o[diff[0]])
                  and re.fullmatch(r"Status: Superseded by \d{4}\b.*", n[diff[0]]))
            if not ok:
                errs.append(f"`{rel}` is Accepted and therefore immutable. Write a new ADR; the only allowed edit "
                            "here is `Status: Superseded by NNNN`")

    if re.fullmatch(r"\.ai/milestones/[^/]+\.md", rel) and not rel.endswith("TEMPLATE.md"):
        if new is None:
            errs.append(f"`{rel}`: this edit cannot be checked for ticks; use Edit or Write")
        else:
            before = tasks(old)
            ev = os.path.join(root, ".ai", "evidence", os.path.basename(rel))
            for task, mark in tasks(new).items():
                if mark in "xX" and before.get(task, " ") == " ":
                    e, _ = evidence.check(ev, task, "tick", root)
                    errs += [f"{task} cannot be ticked: {x}" for x in e]

    if rel == ".ai/STATE.md" and new is not None and len(new.split()) > pol["state_word_cap"]:
        errs.append(f".ai/STATE.md would have {len(new.split())} words (cap {pol['state_word_cap']}): move finished "
                    "detail to .ai/HISTORY.md")

    if errs:
        wf.emit(event, "deny", " ".join(errs))
    if cls == "gated":
        wf.emit(event, "ask", f"`{rel}` is workflow configuration (gate 5). Approve only if you asked for this change; "
                              "the commit will need an .ai/APPROVALS.md row naming it.")
    sys.exit(0)


if __name__ == "__main__":
    main()
