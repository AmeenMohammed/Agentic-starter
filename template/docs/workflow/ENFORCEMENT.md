# What is enforced where

A rule held only in `CLAUDE.md` depends on the agent remembering it. This table says which rules a script also
holds, so nobody mistakes a written rule for an enforced one. Every row marked with a script has cases in
`tests/workflow/run.py`.

| Rule | CLAUDE.md | Guard (Claude Code hook) | Git hook | verify.sh | Reviewer |
|---|---|---|---|---|---|
| No push (`send-pack`, `http-push` too), deploy (preview deploys too; Vercel, Netlify, Fly, Wrangler, Firebase, EAS with options before the action), publish (npm, twine, uv, poetry, hatch, flit), merge, release, repo/secret/workflow change via `gh` or a writing `gh api`, infra change | yes | `guard_bash` deny (also through `npx`/`dlx`/`bunx`/`pnpx`/`bun x`/`uvx`/`pipx run`, `env -S`, git aliases, global options before the action, value-taking ones like `--attr-source` included) + `permissions.deny` | `pre-push` refuses when `CLAUDECODE` is set | — | — |
| No `git add`/`stage` of `-A`/`.`/`:` pathspec magic/`--pathspec-from-file`, `commit -a`, stash, `reset --hard`, `clean -f`, `--no-verify`, `HUSKY=0`, hooksPath change, alias writes, config includes (`include.path`, `includeIf.*.path`, by `git config` or `-c`, attached `-c<key>` too), section renames onto `core`/`alias`/`include*`, `GIT_CONFIG_*` env (prefix, `env`, `export`) (abbreviated options too) | yes | `guard_bash` deny | — | hooksPath checked | — |
| No history plumbing (`commit-tree`, `update-ref`, `fast-import`, `replace`, `filter-branch`) | yes | `guard_bash` deny | — | — | — |
| Commit, pull, cherry-pick, revert, rebase only with the human's approval | yes | `guard_bash` ask | — | — | — |
| Commit message: one line, Conventional (`fixup!`/`squash!` of one too), no Co-Authored-By anywhere in the file | yes | — | `commit-msg` | — | — |
| Never read or write secrets (by name, at any depth) | yes | `guard_bash` deny; `guard_files` deny on Edit/Write and Read/Grep (a Grep glob that names a secret too); `Read(./.env…)` deny rules | pre-commit refuses staged secret files | — | — |
| No committed tokens in known formats (`policy.json` `secret_tokens`: AWS, GitHub, Anthropic, OpenAI, Slack, Shopify, Stripe live, Google API, private-key headers) | yes | — | pre-commit `staged` scans added lines, binary files included; names file and line, never the value | — | — |
| `.ai/.cache/` and `.git/` are never written by the agent | yes | `guard_bash` + `guard_files` deny | — | — | — |
| The user's `~/.claude` settings and hooks, and the global git config (`~/.gitconfig`, `~/.config/git/`), are never written | yes | `guard_bash` + `guard_files` deny | — | — | — |
| `.ai/` edited only with Edit/Write (except `.ai/evidence/`) | yes | `guard_bash` deny | — | — | — |
| Ledgers are append-only | yes | `guard_files` | pre-commit `ledgers` | — | — |
| Accepted ADRs are immutable | yes | `guard_files` | — | — | — |
| Workflow files need approval (gate 5), lint/format configs and their ignore files, `.github/workflows/` and `.github/actions/` included | yes | `guard_bash` + `guard_files` ask | pre-commit `staged` (row added in the same commit) | — | — |
| Destructive SQL through a database client (`psql`, `mysql`, `sqlite3`, … with drop/truncate/delete from/alter table/update … set on the command line) | yes | `guard_bash` ask | — | — | — |
| Dependencies, PRs, outside HTTP writes (curl, wget `--post-*`/`--method`, httpie `POST`/`PUT`/`PATCH`/`DELETE`) need approval (a localhost URL exempts a curl write only when no other URL is present) | yes | `guard_bash` ask | — | — | — |
| No unpinned package downloads (`npx`/`npm exec` of a non-dependency, `bunx`, `pnpx`, `bun x`, `uvx`, `pipx run`, `uv tool run`, `dlx`) | yes | `guard_bash` ask | — | — | — |
| MCP tools that write to outside systems: unknown until the name proves a read | yes | `guard_mcp`: a GraphQL mutation operation (`mutation … {`) anywhere in any input string denies; `mcp_allow` allows; a write word denies; a name starting with a read verb (`mcp_read_verbs`) allows; anything else asks (a deny in bypass or unattended mode) | — | — | — |
| Codex runs read-only; no nested agent without permissions | yes | `guard_bash` deny | — | — | — |
| An ask nobody can see becomes a deny | — | `wf.emit` (bypass or unattended) | — | — | — |
| A crashing guard denies; a guard that cannot start blocks | — | `wf.fail_closed`; every guard command ends `\|\| exit 2` | — | — | — |
| Done means verified + reviewed on the same tree, and that tree is the one committed | yes | `guard_files` tick check | pre-commit `ticks` (reviewed tree = staged tree) | — | verdict |
| Rules hold inside `.worktrees/<name>/` as at the root | yes | `guard_bash` + `guard_files` judge the path inside its checkout | — | — | — |
| The committed tree is the verified tree | yes | — | pre-commit `check-stamp --staged` | writes stamp | runs verify |
| Session ends verified or with the gap recorded | yes | `stop_check` (once per tree) | — | — | — |
| STATE.md stays small | yes | `guard_files` word cap | — | `check-state` | — |
| Guards are actually wired (exact command per event and matcher; no `disableAllHooks`; git hooks executable; settings and git hooks not gitignored) | — | — | — | `config_check` | — |
| NOT RUN only for unconfigured project checks; the stamp is written whole or not at all | — | — | — | marker line, atomic write | — |
| Third-party skills pinned and clean | yes | — | — | `skills_check` | — |
| Prompt files stay inside their word caps (`prompt_word_caps`), and every repo path they name exists | — | — | — | `prompts_check` | — |
| The human approves a commit from a generated file list, not a hand-written one | yes | — | — | — | Change shape |
| Failing check first; tests not vacuous | yes | — | — | — | checklist + review |
| Smallest change, existing patterns, no stray files | yes | — | — | — | review |

## Stated limits
These are known gaps, written down so they are not mistaken for protection:

1. **The Bash guard reads command text; it is not a sandbox.** It does not see inside a script file that is
   written and then run, paths built at run time, targets fed through `xargs`, archives extracted with
   `tar`/`unzip`, `patch`/`git apply` contents, sed's `e` command, or commands typed inside an editor it starts.
   Command substitutions inside an unquoted heredoc are checked; a heredoc fed to a command that runs its own
   language (a database client, `ssh`) is not read.
   Pre-commit still catches gated paths at commit time. `find -exec` is checked as if `{}` were the start path, so
   `find . -exec rm {} +` is refused even when `-name` narrows it.
2. **Interpreter code is checked by mention plus write mechanism.** Code that names a protected path and can write
   anything is refused, even when it only reads that path and writes elsewhere. Use the Read tool to read.
3. **Secrets are recognised by file name** (`policy.json` `secrets`), at any depth. A secret in
   `config/prod.yaml` is not; add your project's secret paths to the policy. In shell commands, loose patterns
   (`*.key`, `id_rsa*`) count only for files that exist, so text like `event.key` is not refused. A Grep over a
   directory with no glob naming a secret relies on Grep honouring `.gitignore`, which lists the env-file family.
   A curl write to a host written without `http(s)://` passes when the command also holds a localhost URL.
   wget and httpie writes have no localhost exemption: a write to a local server asks too (over-protection). A
   GraphQL mutation sent through `gh api graphql -F query=@file` is not seen, because the file is not read.
   The committed-token scan matches exact formats only: a password, a database URL with credentials or a vendor
   not in `secret_tokens` passes, and it runs at commit time, not when the file is written. A false match blocks
   the commit; the human commits it themselves.
4. **A push the Bash guard cannot read is caught only by `pre-push`.** A push, `send-pack` or `http-push` from a
   script file, an interpreter or an alias defined elsewhere passes the guard; `pre-push` refuses it because
   Claude Code sets `CLAUDECODE=1` in every shell it starts. A push that also passes `--no-verify` that way skips
   `pre-push` too.
5. **The ledgers and evidence trust their writer.** A builder could hand-write a review section or an approval row.
   The reviewer report is bound to a tree fingerprint, pre-commit prints the approval rows for the human, and the
   human approves each commit, but none of these proves who wrote a line.
6. **The verify stamp trusts verify.sh.** A script run from a file could forge it; the guards only stop direct
   writes. Pre-commit recomputes the fingerprint but does not rerun the checks.
7. **The MCP guard matches tool names.** A tool that starts with a read verb but also changes something under a word
   no list holds (`fetch_and_store`) passes; of its input only GraphQL mutations are read, not SQL or other
   languages. `query` is left out of the read verbs for that reason. A safe tool that does not start with a read
   verb (`take_screenshot`, `graphql_query`) asks until it is added to `mcp_allow`.
8. **Path matching is case-insensitive** (macOS default). On a case-sensitive file system, `claude.md` is
   protected too: over-protection, not a gap.
9. **Bypass and unattended modes deny every ask.** Work that needs approval parks in STATE `## Waiting`.
10. **Hooks run only while `.claude/settings.json` is valid.** verify (`config_check`) and the SessionStart hook
   both report a broken config, but a session started with broken settings runs unguarded until it is fixed.
11. **The human can bypass git hooks** (`--no-verify`). That is their call; the agent cannot.
12. **A pinned skill's scripts are trusted once pinned.** `skills_check` refuses binaries, hook registration,
    piped installers and known tracking SDKs, and pins every file, but it does not read what a script does at run
    time. Two bundled skills reach the network by design: `taste-skill`'s `assets.mjs` searches Openverse and
    Wikimedia for openly licensed images, and its `inspect.mjs` starts the local Chrome. Read a skill's scripts
    again before re-pinning it.
13. **Destructive SQL is seen only on the command line.** SQL in a file (`psql -f`), piped or fed by a heredoc, or
    sent by an ORM, a migration tool or a script is not read. Gate 6 still holds in CLAUDE.md. The match reads
    the command line, not SQL syntax, so the words inside a string literal (`select 'drop table x'`) ask too.
14. **Check configs are protected by file name.** Inline disables (`eslint-disable`, `# noqa`, `@ts-ignore`), a
    config embedded in `package.json` or `pyproject.toml`, and build or test configs (`vite.config.*`,
    `tsconfig.json`) are not gated; the reviewer looks for those.
15. **Keep-awake and the stop-failure notice are conveniences, not guards.** They run on macOS (the notice also on
    Linux with `notify-send`), fail open, and nothing checks that they are wired. A closed lid on battery still
    sleeps, and the hold ends 4 h after the last prompt.
16. **`prompts_check` sees backticked paths only.** A path written without backticks, or built from a placeholder
    (`.ai/evidence/M<n>.md`), is not checked; a word cap counts words, not how much of a file the agent reads.
