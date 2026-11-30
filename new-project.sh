#!/usr/bin/env bash
# Start a project from the agentic starter. Run it yourself, not through an agent:
#   ./new-project.sh [--dry-run] <project-dir>
# Copies template/ into <project-dir>, renames dot-claude/ to .claude/, merges .gitignore, then runs
# scripts/setup.sh (git init, core.hooksPath, executable bits, the first approval row).
set -euo pipefail

dry=0
if [ "${1:-}" = "--dry-run" ]; then dry=1; shift; fi
target="${1:-}"
if [ -z "$target" ]; then
  echo "usage: $0 [--dry-run] <project-dir>" >&2
  exit 2
fi
src="$(cd "$(dirname "$0")/template" && pwd)"
files="$(cd "$src" && find . -type f ! -name .DS_Store ! -path '*/__pycache__/*' ! -name .gitignore | sed 's|^\./||')"

# Check everything before writing anything: a half-copied install is worse than none.
clash=""
for f in CLAUDE.md .claude .ai .githooks; do
  if [ -e "$target/$f" ]; then clash="$clash $f"; fi
done
while IFS= read -r rel; do
  dest="${rel/#dot-claude\//.claude/}"
  if [ -e "$target/$dest" ]; then clash="$clash $dest"; fi
done <<< "$files"
if [ -n "$clash" ]; then
  echo "refusing: $target already has:$clash" >&2
  echo "Nothing was copied. Merge by hand (template/docs/workflow/ADAPTING.md)." >&2
  exit 1
fi
# setup.sh reads the effective value, global and system config included, so this preflight does too.
if git -C "$target" rev-parse --git-dir >/dev/null 2>&1; then
  hp="$(git -C "$target" config --get core.hooksPath || true)"
else
  hp="$(git config --global --get core.hooksPath || git config --system --get core.hooksPath || true)"
fi
if [ -n "$hp" ] && [ "$hp" != ".githooks" ]; then
  echo "refusing: core.hooksPath is \`$hp\` for $target (husky, a hook manager or a global setting); the" >&2
  echo "workflow's hooks would replace those. Nothing was copied. Merge by hand (template/docs/workflow/ADAPTING.md)." >&2
  exit 1
fi

run() { if [ "$dry" -eq 1 ]; then echo "would: $*"; else "$@"; fi; }

run mkdir -p "$target"
while IFS= read -r rel; do
  dest="$target/${rel/#dot-claude\//.claude/}"
  run mkdir -p "$(dirname "$dest")"
  run cp -p "$src/$rel" "$dest"
done <<< "$files"

if [ -f "$target/.gitignore" ]; then
  if [ "$dry" -eq 0 ] && [ -s "$target/.gitignore" ] && [ -n "$(tail -c 1 "$target/.gitignore")" ]; then
    printf '\n' >> "$target/.gitignore"  # the last line had no newline; appending would join two patterns
  fi
  while IFS= read -r line; do
    if [ -n "$line" ] && ! grep -qxF -- "$line" "$target/.gitignore"; then
      if [ "$dry" -eq 1 ]; then echo "would append to .gitignore: $line"; else printf '%s\n' "$line" >> "$target/.gitignore"; fi
    fi
  done < "$src/.gitignore"
else
  run cp -p "$src/.gitignore" "$target/.gitignore"
fi

if [ "$dry" -eq 1 ]; then
  echo "would: bash $target/scripts/setup.sh"
else
  bash "$target/scripts/setup.sh"
fi
