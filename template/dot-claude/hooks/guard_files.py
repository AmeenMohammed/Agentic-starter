#!/usr/bin/env python3
"""PreToolUse guard for Edit, Write, MultiEdit and NotebookEdit, and for Read and Grep (secrets only).

Computes the file's content after the edit and checks it: hard and secret paths are denied, append-only ledgers
must keep every earlier line, an Accepted ADR only changes its Status line to `Superseded by NNNN` and a superseded
one never changes, a milestone task is ticked only with evidence (evidence.py --for-tick), and workflow files ask
the human.
"""
import fnmatch
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evidence  # noqa: E402
import wf  # noqa: E402

wf.fail_closed()

STATUS_RE = re.compile(r"^Status: (.+)$")
SECRET_MSG = "may hold secrets: agents never read or write it. Ask the human for the value, or use the matching .env.example."


def secret_glob(glob, pol):
    """A Grep glob selects secrets when it would match a file named like one (`**/.env`, `*.pem`). A glob of only
    wildcards (`*`) is left alone: it names no file, and searching a whole tree is normal work."""
    base = glob.rsplit("/", 1)[-1].lower()
    if not re.sub(r"[*?\[\]{}!,]", "", base):
        return False
    samples = [p.replace("*", "x").lower() for p in pol["secrets"]]
    return any(fnmatch.fnmatchcase(s, base) and wf.is_secret(s, pol) for s in samples)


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


def main():
    event = wf.read_event()
    tool = event.get("tool_name", "")
    ti = event.get("tool_input") or {}
    root, pol = wf.repo_root(), wf.policy()
    cwd = event.get("cwd") or root
    path = ti.get("file_path") or ti.get("notebook_path") or (ti.get("path") if tool == "Grep" else None) or cwd
    full = os.path.realpath(os.path.expanduser(path if os.path.isabs(path) else os.path.join(cwd, path)))
    rel = wf.rel_path(full, root)
    if wf.is_secret(rel if rel is not None else os.path.basename(full), pol):
        wf.emit(event, "deny", f"`{rel or full}` {SECRET_MSG}")
    if tool == "Grep" and secret_glob(ti.get("glob") or "", pol):
        wf.emit(event, "deny", f"Grep glob `{ti['glob']}` selects secret files: {SECRET_MSG}")
    if tool in ("Read", "Grep"):
        sys.exit(0)
    if wf.user_safety_path(full):
        wf.emit(event, "deny", "`~/.claude` settings and hooks, and the global git config, are the user's own safety "
                               "configuration: never edited by an agent.")
    if rel is None:
        sys.exit(0)
    inner = wf.checkout_rel(rel)
    if inner != rel:
        # Judged inside its own checkout: ticks need that checkout's evidence, stamp and tree.
        root, rel = os.path.join(root, rel[:len(rel) - len(inner)].rstrip("/")), inner
    cls = wf.classify(rel, pol)
    if cls == "hard":
        wf.emit(event, "deny", f"`{rel}` is written only by scripts/verify.sh or git itself, never by an agent.")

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

    if re.fullmatch(r"\.ai/adr/\d{4}-[^/]+\.md", rel, re.I) and old:
        status = next((STATUS_RE.match(l) for l in old.splitlines() if STATUS_RE.match(l)), None)
        state = status.group(1).strip() if status else ""
        if state.startswith("Superseded") and new != old:
            errs.append(f"`{rel}` is superseded and therefore immutable. Write a new ADR that refers to it")
        elif state.startswith("Accepted"):
            o, n = old.splitlines(), (new or "").splitlines()
            diff = [i for i in range(max(len(o), len(n))) if (o[i:i + 1] or [None]) != (n[i:i + 1] or [None])]
            ok = (new is not None and len(o) == len(n) and len(diff) == 1 and STATUS_RE.match(o[diff[0]])
                  and re.fullmatch(r"Status: Superseded by \d{4}\b.*", n[diff[0]]))
            if not ok:
                errs.append(f"`{rel}` is Accepted and therefore immutable. Write a new ADR; the only allowed edit "
                            "here is `Status: Superseded by NNNN`")

    if evidence.is_milestone(rel):
        if new is None:
            errs.append(f"`{rel}`: this edit cannot be checked for ticks; use Edit or Write")
        else:
            before = evidence.tasks(old)
            ev = os.path.join(root, ".ai", "evidence", os.path.basename(rel))
            for task, mark in evidence.tasks(new).items():
                if mark in "xX" and before.get(task, " ") == " ":
                    e, _ = evidence.check(ev, task, "tick", root)
                    errs += [f"{task} cannot be ticked: {x}" for x in e]

    if rel.lower() == ".ai/state.md" and new is not None and len(new.split()) > pol["state_word_cap"]:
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
