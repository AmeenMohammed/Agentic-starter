#!/usr/bin/env python3
"""Stop hook: before a session ends, the tree must be verified or the gap recorded. Blocks at most once per tree, so
a session that has recorded why verify cannot run is not held forever."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wf  # noqa: E402


def main():
    try:
        event = wf.read_event()
    except ValueError:
        event = {}
    if event.get("stop_hook_active"):
        sys.exit(0)
    root = wf.repo_root()
    fp = wf.fingerprint(root)
    if not fp:
        sys.exit(0)
    reasons = []
    st = wf.stamp(root)
    marker = os.path.join(root, ".ai", ".cache", "stop-reminded")
    try:
        last = open(marker, encoding="utf-8").read().strip()
    except OSError:
        last = ""
    if fp != st and last != fp:
        reasons.append(
            f"The tree changed since the last passing verify (stamp: {'stale' if st else 'none'}). Before ending: "
            "run `bash scripts/verify.sh` and paste its RESULT line under the task's `## T<k> proof`; if it cannot "
            "run, write `Parked: P<i> NOT RUN — <reason>` there and add the item to `.ai/STATE.md ## Waiting`.")
    reasons += [e + "." for e in wf.check_state(root, wf.policy())]
    if not reasons or last == fp:
        sys.exit(0)
    os.makedirs(os.path.dirname(marker), exist_ok=True)
    with open(marker, "w", encoding="utf-8") as f:
        f.write(fp)
    reasons.append("Update `.ai/STATE.md ## Now` with where this stops. (This reminder fires once per tree.)")
    print(json.dumps({"decision": "block", "reason": " ".join(reasons)}))
    sys.exit(0)


if __name__ == "__main__":
    main()
