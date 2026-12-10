# Adapting the workflow to a project

Each change below is gate 5: make it with the human's approval and an `.ai/APPROVALS.md` row in the same commit.

## First hour
1. **Project checks** (`scripts/project-checks.sh`, ~15 min): replace the placeholder with the project's lint,
   type-check, test and build commands, failing fast. Exit 0 on pass and 1 on fail. Every check must write only
   gitignored paths, or verify fails because the tree changed while it ran.
2. **Secrets** (`.claude/hooks/policy.json` `secrets`, ~5 min): add any secret file this stack uses
   (`config/master.key`, `*.tfvars`, `serviceAccount.json`).
3. **Deny commands** (`deny_commands`, ~10 min): add this project's deploy and production commands. Patterns run
   against the command after env assignments and wrappers are removed, anchored with `^`.
4. **MCP tools** (`mcp_allow`, as needed): an MCP tool is allowed when its name starts with a read verb
   (`mcp_read_verbs`), denied when any word of it is a write word, and asks otherwise. When such a tool is safe
   here (a local browser, a scratch database, `take_screenshot`, `resolve-library-id`), add its exact name or a
   narrow glob.

## Adding a gated path
Add it to `gated` in `policy.json`; the Bash guard, the file guard and pre-commit all read that one list. Add a
test case for it in `tests/workflow/run.py`.

## Adding a check to verify
Project checks go in `scripts/project-checks.sh`. Workflow checks (about the agent setup itself) go in
`scripts/verify.sh` as a new `step`, with a failing case in `tests/workflow/run.py`.

## Unattended runs
`touch .ai/.cache/unattended` (the human runs this; agents cannot write `.ai/.cache/`). Every ask becomes a deny,
and the agent parks those items in `.ai/STATE.md ## Waiting`. Remove the file to go back to attended mode.

Two hooks help a long run survive on macOS: `keep_awake.sh` holds idle sleep for 4 h after each prompt (released at
session end; off with `WF_KEEP_AWAKE=0` in the environment), and `notify_stop_failure.sh` shows a desktop
notification when a turn stops on an API error. Remove their entries from `.claude/settings.json` to drop them.

## Prompt sizes
`prompt_word_caps` in `policy.json` caps CLAUDE.md, AGENTS.md, each command, agent and local skill. When a command
outgrows its cap, move a procedure only some runs need into its own file and name that file where it applies;
`prompts_check` fails on a named path that does not exist. Raise a cap only when the text is all needed every run.

## Projects that call the Claude API
Use the `claude-api` skill that ships with Claude Code (`/claude-api`); do not copy it into `.claude/skills/`. A
pinned copy freezes model ids and pricing that must stay current, and `skills_check` refuses it for its telemetry
and hook text. Its `preserved-thinking-migration` subcommand sends billed API requests: approve the stated cost
first.

## Adopting into an existing repository
`new-project.sh` checks everything before it copies anything. It refuses a directory that already has
`CLAUDE.md`, `.claude/`, `.ai/`, `.githooks/` or any file the template would write (it lists them all), and a
repository whose `core.hooksPath` points elsewhere (husky or another hook manager); `scripts/setup.sh` refuses the
same. For such a repository, copy the template by hand: merge `CLAUDE.md` rules into the existing one, merge
`.claude/settings.json` hooks and deny rules into the existing settings, and point `core.hooksPath` at `.githooks`
only after folding the existing git hooks into `.githooks/pre-commit` and `.githooks/pre-push`. Then run
`bash scripts/verify.sh` until it passes (~45 min in total).

## Removing a rule
Delete its test cases, its policy entry and its row in `ENFORCEMENT.md` in the same change, and say in the
APPROVALS row why it is no longer needed.
