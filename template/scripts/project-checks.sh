#!/usr/bin/env bash
# This project's own checks: lint, types, tests, build. scripts/verify.sh runs this file.
# Exit 0 when every check passes, 1 when one fails, 3 while the project has no checks yet.
# A check that writes files (coverage, build output) must write only gitignored paths, or verify fails.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "project checks: not configured. Replace this block with the project's commands, for example:"
echo "  npm run lint && npm run typecheck && npm test -- --run && npm run build"
echo "  ruff check . && mypy . && pytest -q"
exit 3
