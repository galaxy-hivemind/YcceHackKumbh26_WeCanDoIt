---
name: update-status
description: Synchronize Project_Status.md, ROADMAP, FEATURE_BACKLOG, DECISIONS and TEST_REPORT with what has actually been done and verified.
argument-hint: [optional note]
allowed-tools: Read, Grep, Glob, Edit, Write, Bash(git status:*), Bash(git log:*), Bash(git diff:*), Bash(ls:*)
---

# /update-status

1. Derive facts from evidence only: iteration files and their `status:` in `docs/prompts/*`, `git log`, `TEST_REPORT.md`, `SECURITY_AUDIT.md`, `BUG_TRACKER.md`. Do not run tests here unless asked; cite the report entry and date instead.
2. Update `docs/development/Project_Status.md` (phase, milestone, completed/in-progress/pending/blocked, open Critical/High findings, open bugs, latest test result and date, offline status, latest iteration, next tasks). Link to details; do not duplicate reports.
3. Sync `FEATURE_BACKLOG.md`, `ROADMAP.md`, `DECISIONS.md` for changed items.
4. Report discrepancies you found (e.g. a prompt marked COMPLETED with no test evidence) instead of smoothing them over.
5. Never invent progress. "Not verified" is a valid status.
