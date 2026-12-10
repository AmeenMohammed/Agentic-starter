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
claude                                  # then: /brief, then /milestone <goal>
```
`/milestone <goal>` runs one milestone start to finish: plan (you approve), then build, review and commit each task
(you approve each commit), then close it into `.ai/HISTORY.md`. Run `/milestone` again to resume. The steps also
run one at a time: `/plan-milestone`, `/build-task T<k>`, `/review T<k>`.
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
| `dot-claude/hooks/policy.json` | The single list of protected paths, denied and asked commands, MCP write words and read verbs, prompt word caps |
| `dot-claude/hooks/guard_bash.py` | Bash tripwire: push/deploy/publish, destructive git, writes to protected paths through redirects, `sh -c`, heredocs (and `$( )` inside unquoted ones), `eval`, interpreters, cp/mv/sed -i/dd/…, git config includes, destructive SQL (ask) |
| `dot-claude/hooks/guard_files.py` | Edit/Write guard: secrets, append-only ledgers, immutable ADRs, evidence-gated ticks, STATE word cap; Read/Grep guard: secrets at any depth |
| `dot-claude/hooks/guard_mcp.py` | MCP tools are unknown until their name proves a read: a GraphQL mutation in the input or a write word denies, a name starting with a read verb allows, anything else asks (deny when unattended); `mcp_allow` overrides all but the mutation check |
| `dot-claude/hooks/stop_check.py` | Before a session ends: verify the tree or record why not (once per tree) |
| `dot-claude/hooks/session_start.sh` | Prints STATE, the stamp status and config warnings at session start |
| `dot-claude/hooks/keep_awake.sh`, `notify_stop_failure.sh` | macOS: hold idle sleep for 4 h after each prompt (released at session end); a desktop notification when a turn stops on an API error. Fail open |
| `dot-claude/hooks/{wf,evidence,approvals,config_check,skills_check,prompts_check}.py` | Shared library and the checks behind verify and pre-commit; `wf.py changed-files` prints the file list a commit is approved from |
| `dot-claude/agents/` | `reviewer` (verdict), `defect-hunter` (plan-blind, no verdict), `researcher` (cited facts), `builder-check` (questions a plan leaves open) |
| `dot-claude/commands/` | `/brief` `/milestone` `/adr` `/plan-milestone` `/build-task` `/verify` `/review` `/second-opinion` `/recheck` `/retro` |
| `dot-claude/skills/` | Own: `create-skill` (incl. pinning third-party skills), `guard-change`, `ui-state-coverage`. Pinned third-party: see below |
| `.githooks/` | `pre-commit` (staged tree = verified tree, ledgers, ticks, approval rows, committed tokens in known formats), `commit-msg`, `pre-push` (refuses a push from an agent's shell) |
| `scripts/` | `verify.sh`, `project-checks.sh` (yours to fill), `setup.sh` |
| `tests/workflow/run.py` | 633 cases for every guard and check, run in a throwaway repository |
| `.ai/` | STATE, BRIEF, APPROVALS, MISTAKES, HISTORY, CHECKLIST, PREVENTIONS, and templates for ADRs, milestones, evidence, findings |
| `docs/workflow/` | LOOP (why), FORMATS (exact line formats), ENFORCEMENT (rule → layer, stated limits), ADAPTING |

## Bundled third-party skills
Each one is copied from upstream at a fixed commit with its license, and every file is pinned by sha256 in
`template/skills-lock.json`. `verify.sh` fails if a file changes, appears or disappears.

| Skill | Upstream (version) | License | What it is for | Notes |
|---|---|---|---|---|
| `caveman` | juliusbrussee/caveman (main @ `41d4d9a`) | Apache-2.0 (+ MIT notice) | Compressed chat replies | Text only |
| `verification-before-completion` | obra/superpowers (`22f0b46`) | MIT | Evidence before any "done" claim | Text only |
| `using-git-worktrees` | obra/superpowers (`22f0b46`) | MIT | Isolated parallel work | `.worktrees/` is pre-ignored |
| `systematic-debugging` | obra/superpowers (`22f0b46`) | MIT | Root cause before any fix | Text only. `find-polluter.sh` left out: it reports "clean" when no test ran |
| `impeccable` | pbakaus/impeccable (`skill-v3.0.7`) | Apache-2.0 | Design, critique, polish | 4.2+ downloads a native engine binary and registers hooks, so 3.0.7 is pinned. Its `npx impeccable` live mode asks first |
| `click-path-audit` | affaan-m/ecc (`4adeee6`) | MIT (repository root) | Traces each button's handler call by call for later calls that undo earlier ones | Text only |
| `emil-design-eng` | emilkowalski/skill (`cdc447a`) | MIT | Interaction and motion craft | Text only |
| `taste-skill` | Leonxlnx/taste-skill (`v2.0.0`) | MIT | Visual direction for new pages | Newer versions ship 36 MB of images and a Stop hook. Uses the network for open image search and starts local Chrome |
| `ui-ux-pro-max` | nextlevelbuilder/ui-ux-pro-max-skill (`8dcc92c`) | MIT | Style, palette and font search (local Python over CSV) | No network calls |

To update one: fetch the new version, read every file, re-pin it (skill `create-skill`), and run the workflow tests.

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
