---
name: verify-feature
description: Verify an implemented iteration against its approved prompt's acceptance criteria and the CLAUDE.md quality gates. Reports PASS/FAIL per criterion.
argument-hint: <iteration number, e.g. 001>
allowed-tools: Read, Grep, Glob, Bash(git status:*), Bash(git diff:*), Bash(git log:*), Bash(uv run:*), Bash(npm run:*), Bash(npx:*), Bash(pytest:*), Bash(./scripts/*), Bash(python3 scripts/*)
---

# /verify-feature

1. Locate `docs/prompts/{approved,completed}/ITERATION_$ARGUMENTS_*.md`; read it fresh.
2. Call `qa-engineer` to run the tests, lint and type checks, and judge every acceptance criterion individually.
3. If the change touches input parsing, files, API/WebSocket, networking, dependencies or safety-critical calculations, call `security-auditor` on the changed files.
4. Run `./scripts/check.sh` and, for offline-relevant work, the offline check described in `TEST_STRATEGY.md`.
5. Output a table: criterion → PASS / FAIL / NOT VERIFIED → evidence. List the quality gates from `CLAUDE.md` with status.
6. Record: append to `docs/quality/TEST_REPORT.md`; record bugs in `BUG_TRACKER.md`; record security findings in `SECURITY_AUDIT.md` (after showing them to the developer). Do not mark COMPLETED here; `/feature` decides.

Never hide or soften failures.
