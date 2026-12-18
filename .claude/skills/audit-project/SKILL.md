---
name: audit-project
description: Project-wide security, architecture and quality audit. Runs installed scanners, calls security-auditor and architect, and records findings.
argument-hint: [security|architecture|quality|all]
disable-model-invocation: true
allowed-tools: Read, Grep, Glob, Bash(git status:*), Bash(git diff:*), Bash(git log:*), Bash(semgrep:*), Bash(bandit:*), Bash(pip-audit:*), Bash(gitleaks:*), Bash(trivy:*), Bash(npm audit:*), Bash(uv run:*), Bash(./scripts/*)
---

# /audit-project

Scope = `$ARGUMENTS` (default `all`).

1. **Scanners** (run only those installed; report which were missing, never pretend): `gitleaks detect`, `semgrep --config auto` (offline needs a local ruleset), `bandit -r src`, `pip-audit`, `npm audit` (needs registry or cached advisory data; say so if offline), `trivy fs .`.
2. **security-auditor** on the full tree for scope security; **architect** for drift between `ARCHITECTURE.md` and the code; **qa-engineer** for coverage gaps and flaky tests.
3. Present findings to the developer first. Then, with their go-ahead, record them in `docs/quality/SECURITY_AUDIT.md` (lifecycle: DISCOVER → DOCUMENT → VALIDATE → PRIORITIZE → PLAN FIX → APPROVE → IMPLEMENT → RETEST → CLOSE) and `BUG_TRACKER.md`. Do not fix anything; use `/fix-findings`.
4. Never dismiss, downgrade or delete a finding without the developer's explicit decision (use status False Positive / Accepted Risk with a reason).
5. Update the open-critical/high counts in `Project_Status.md` via `/update-status`.
