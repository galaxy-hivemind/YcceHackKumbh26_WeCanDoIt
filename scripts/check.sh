#!/usr/bin/env bash
# Run every check that is available today. Reports honestly what was skipped.
set -u
cd "$(dirname "$0")/.."
rc=0
echo "== workflow validation"; python3 scripts/validate_workflow.py || rc=1
if [ -f pyproject.toml ] && command -v uv >/dev/null; then
  echo "== python tests"; uv run pytest -q || rc=1
  echo "== ruff"; uv run ruff check . || rc=1
else echo "== python tests: SKIPPED (no pyproject.toml yet)"; fi
if [ -f frontend/package.json ] && [ -d frontend/node_modules ]; then
  echo "== frontend typecheck + unit tests"; npm --prefix frontend run typecheck || rc=1; npm --prefix frontend test || rc=1
  echo "== frontend e2e"; npm --prefix frontend run e2e || rc=1
else echo "== frontend tests: SKIPPED (no frontend yet)"; fi
if command -v gitleaks >/dev/null; then echo "== gitleaks"; gitleaks detect --no-banner || rc=1
else echo "== gitleaks: SKIPPED (not installed)"; fi
exit $rc
