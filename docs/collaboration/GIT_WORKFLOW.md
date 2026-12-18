# Git Workflow

## Branches
`main` is protected by convention: no direct commits (enable GitHub branch protection requiring a PR and one review; that setting is not configured yet). Names: `feat/<slug>`, `fix/<slug>`, `test/<slug>`, `docs/<slug>`, `chore/<slug>`, `security/<slug>`.

## Commits (Conventional Commits)
`type(scope): imperative summary` + body explaining *why*. Types: feat, fix, test, docs, security, chore, refactor, perf. Scopes: signal, localization, geometry, defects, structural, planning, api, ui, learning, workflow.
Examples: `feat(localization): add multi-channel waveform ingestion`, `fix(signal): correct GCC-PHAT delay estimation`, `security(api): validate uploaded waveform files`.
Never "update" or "fix bugs". End each commit message with the attribution trailer your tooling adds.

## Before committing
1. `git diff --staged` reviewed. 2. Relevant tests and `./scripts/check.sh` pass. 3. No secrets, large generated files, debug leftovers, unverified datasets (repo is public). 4. Docs updated.

## Pull requests
Small and focused. Description: what/why, iteration file, tests run with results, security review status, docs updated, offline verified?, known gaps. The other developer reviews (or, if unavailable, a self-review checklist is recorded). Merge only with explicit approval of both; squash or merge-commit is the team's call, but history of approved prompts stays traceable.

## Forbidden without explicit authorization
Force-push, `reset --hard`, `clean -f`, rewriting shared history, deleting another's branch or uncommitted work. A project hook denies or asks on these (`.claude/hooks/hooks.py`); hooks are a safety net, not a substitute for care.
