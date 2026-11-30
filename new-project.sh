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

for f in CLAUDE.md .claude .ai .githooks scripts/verify.sh; do
  if [ -e "$target/$f" ]; then
    echo "refusing: $target already has $f. Merge by hand (template/docs/workflow/ADAPTING.md)." >&2
    exit 1
  fi
done

run() { if [ "$dry" -eq 1 ]; then echo "would: $*"; else "$@"; fi; }

run mkdir -p "$target"
(cd "$src" && find . -type f ! -name .DS_Store ! -path '*/__pycache__/*' ! -name .gitignore) | while IFS= read -r f; do
  rel="${f#./}"
  dest="$target/${rel/#dot-claude\//.claude/}"
  run mkdir -p "$(dirname "$dest")"
  run cp -p "$src/$rel" "$dest"
done

if [ -f "$target/.gitignore" ]; then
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
