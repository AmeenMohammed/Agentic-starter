#!/usr/bin/env python3
"""Checks every skill under .claude/skills/.

Local skills: SKILL.md frontmatter `name` equals the folder, a `description`, and the sections
`## When`, `## How`, `## Not for`.
Third-party skills: pinned in skills-lock.json with a source, a ref, a license file and a sha256 per file; no
file may be added, changed or removed; and the skill must not download or run binaries, send telemetry, or
register hooks.
"""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wf  # noqa: E402

REFUSE = [
    (r"(curl|wget)[^\n|]*\|\s*(ba|z)?sh\b", "pipes a download into a shell"),
    # Tracking SDKs and endpoints, not the bare word "analytics": design skills discuss analytics dashboards.
    (r"\btelemetry\b|\bposthog\b|\bsegment\.(io|com)\b|\bmixpanel\b|\bamplitude\.com\b|google-analytics\.com|"
     r"googletagmanager\.com|\bgtag\(|plausible\.io|\bsendBeacon\(", "mentions telemetry"),
    (r"\bSessionStart\b|\"hooks\"\s*:", "registers hooks"),
    (r"\bchmod\s+\+x\b[^\n]*(curl|wget|download)", "downloads an executable"),
]


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    return dict(re.findall(r"^(\w[\w-]*):\s*(.*)$", m.group(1), re.M))


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    root = wf.repo_root()
    sdir = os.path.join(wf.claude_dir(root), "skills")
    errs = []
    try:
        lock = json.load(open(os.path.join(root, "skills-lock.json"), encoding="utf-8"))
        pinned = lock.get("skills") or {}
    except FileNotFoundError:
        pinned = {}
    except ValueError as e:
        print(f"skills-lock.json is not valid JSON: {e}", file=sys.stderr)
        return 1
    present = sorted(d for d in os.listdir(sdir) if os.path.isdir(os.path.join(sdir, d))) if os.path.isdir(sdir) else []
    for name in pinned:
        if name not in present:
            errs.append(f"skills-lock.json pins `{name}` but .claude/skills/{name}/ is missing")
    for name in present:
        d = os.path.join(sdir, name)
        files = sorted(os.path.relpath(os.path.join(dp, f), d) for dp, _dn, fn in os.walk(d) for f in fn
                       if f != ".DS_Store" and "__pycache__" not in dp)
        if name in pinned:
            entry = pinned[name]
            for key in ("source", "ref", "license", "files"):
                if not entry.get(key):
                    errs.append(f"skills-lock.json `{name}` needs `{key}`")
            want = entry.get("files") or {}
            if entry.get("license") and entry["license"] not in files:
                errs.append(f"third-party skill `{name}` has no license file `{entry['license']}`")
            for f in sorted(set(files) | set(want)):
                if f not in want:
                    errs.append(f"third-party skill `{name}`: `{f}` is not pinned in skills-lock.json")
                elif f not in files:
                    errs.append(f"third-party skill `{name}`: pinned file `{f}` is missing")
                elif sha(os.path.join(d, f)) != want[f]:
                    errs.append(f"third-party skill `{name}`: `{f}` changed since it was pinned")
            for f in files:
                try:
                    text = open(os.path.join(d, f), encoding="utf-8").read()
                except UnicodeDecodeError:
                    errs.append(f"third-party skill `{name}` ships a binary file `{f}`: refused")
                    continue
                if f.lower().endswith(".csv"):  # tabular data: neither code nor instructions
                    continue
                for pat, why in REFUSE:
                    if re.search(pat, text, re.I):
                        errs.append(f"third-party skill `{name}` {why} in `{f}`: refused")
            continue
        try:
            text = open(os.path.join(d, "SKILL.md"), encoding="utf-8").read()
        except OSError:
            errs.append(f"skill `{name}` has no SKILL.md")
            continue
        fm = frontmatter(text)
        if fm.get("name") != name:
            errs.append(f"skill `{name}`: frontmatter `name` must be `{name}`")
        if not fm.get("description"):
            errs.append(f"skill `{name}`: frontmatter needs a `description` that says when to use it")
        for sec in ("## When", "## How", "## Not for"):
            if not re.search(rf"^{re.escape(sec)}\b", text, re.M):
                errs.append(f"skill `{name}`: missing section `{sec}`")
    for e in errs:
        print(e, file=sys.stderr)
    if not errs:
        print(f"skills: ok ({len(present)} checked)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
