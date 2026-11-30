# Agentic starter

A project skeleton for building software with Claude Code in a **verify → review → feedback loop**. The agent's
claims count only when a check outside the agent confirms them, and the checks run as hooks, so they do not depend
on the agent remembering the rules.

This folder is an **inert template**. The agent configuration lives in `template/dot-claude/`, which Claude Code
does not load, so opening this folder in Claude Code runs no hooks. `new-project.sh` copies the template into a
project and renames `dot-claude/` to `.claude/`.

## Quick start (~25 min)
```bash
./new-project.sh ~/work/my-project      # copy + setup (try --dry-run first)
cd ~/work/my-project
$EDITOR scripts/project-checks.sh       # your lint/test/build commands (~15 min)
bash scripts/verify.sh                  # must end: RESULT: PASS — stamped tree <fp>
git add -A && git commit -m "chore: start project from agentic-starter"
claude                                  # then: /brief, /plan-milestone, /build-task T1, /review T1
```
Needs `git`, `bash` and `python3` (3.8 or later, standard library only).

## The loop
```
 brief -> plan-milestone -> build-task ──> verify ──> review ──> tick ──> commit (human)
                              ^   │          │ FAIL     │ REJECTED
                              │   └──────────┘          v
                              └──── fix round (max 3, then ask the human)
 every rejection or correction -> /retro -> MISTAKES -> PREVENTIONS -> a check that runs
```
- **Verify** (`scripts/verify.sh`) checks the workflow wiring, runs the workflow tests and your project checks on
  a fixed tree, then stamps that tree's fingerprint.
- **Review** is a fresh-context agent bound to that fingerprint. A task can be ticked only when the current tree
  passed verify **and** the latest review approved that same tree. The file guard enforces this.
- **Feedback**: mistakes become checks: a test, a guard case or a verify step.

Details: [template/docs/workflow/LOOP.md](template/docs/workflow/LOOP.md).

## What is inside `template/`
| Path | What it does |
|---|---|
| `CLAUDE.md` | The rules: loop, done-means, gates, hard rules, feedback, output contract |
| `AGENTS.md` | Codex's role: read-only second opinion |
| `dot-claude/settings.json` | Hook wiring, deny rules, no commit attribution |
| `dot-claude/hooks/policy.json` | The single list of protected paths, denied and asked commands, MCP write words |
| `dot-claude/hooks/guard_bash.py` | Bash tripwire: push/deploy/publish, destructive git, writes to protected paths through redirects, `sh -c`, heredocs, `eval`, interpreters, cp/mv/sed -i/dd/… |
| `dot-claude/hooks/guard_files.py` | Edit/Write guard: secrets, append-only ledgers, immutable ADRs, evidence-gated ticks, STATE word cap |
| `dot-claude/hooks/guard_mcp.py` | Denies MCP tools whose names write to outside systems unless allow-listed |
| `dot-claude/hooks/stop_check.py` | Before a session ends: verify the tree or record why not (once per tree) |
| `dot-claude/hooks/session_start.sh` | Prints STATE, the stamp status and config warnings at session start |
| `dot-claude/hooks/{wf,evidence,approvals,config_check,skills_check}.py` | Shared library and the checks behind verify and pre-commit |
| `dot-claude/agents/` | `reviewer` (verdict), `defect-hunter` (plan-blind, no verdict), `researcher` (cited facts) |
| `dot-claude/commands/` | `/brief` `/adr` `/plan-milestone` `/build-task` `/verify` `/review` `/second-opinion` `/recheck` `/retro` |
| `dot-claude/skills/` | `create-skill` (incl. pinning third-party skills), `guard-change` |
| `.githooks/` | `pre-commit` (staged tree = verified tree, ledgers, ticks, approval rows), `commit-msg` |
| `scripts/` | `verify.sh`, `project-checks.sh` (yours to fill), `setup.sh` |
| `tests/workflow/run.py` | 170+ cases for every guard and check, run in a throwaway repository |
| `.ai/` | STATE, BRIEF, APPROVALS, MISTAKES, HISTORY, CHECKLIST, PREVENTIONS, and templates for ADRs, milestones, evidence, findings |
| `docs/workflow/` | LOOP (why), FORMATS (exact line formats), ENFORCEMENT (rule → layer, stated limits), ADAPTING |

## Design choices, and where they came from
- **Deny over ask.** An ask never prompts in bypassPermissions mode, so it silently allowed. Asks become denies
  whenever nobody would see them.
- **Exact formats over word lists.** Verdicts, proof lines and approval rows each have one parseable form. Keyword
  checks were patched round after round and kept missing phrasings.
- **Wired or it does not count.** One earlier setup had complete hook code with an empty `"hooks": {}`, so nothing
  ran. verify now fails when a guard is not registered.
- **One source of protected paths** (`policy.json`), read by every guard and by pre-commit.
- **Fail closed.** A crashing guard denies.
- **Bound to a tree.** Review and verify name the fingerprint they saw, so "approved" cannot drift onto later
  edits.
- **The human holds the outward actions:** commit approval, push, deploy, merge, and approval of workflow changes.

Known gaps are listed in [template/docs/workflow/ENFORCEMENT.md](template/docs/workflow/ENFORCEMENT.md#stated-limits).

## Changing the starter itself
Edit files under `template/`. Keep `dot-claude/` named that way here; `new-project.sh` does the rename. Run
`python3 -I template/tests/workflow/run.py` after any change to a hook or policy.
