---
name: fix-findings
description: Prepare an approved remediation plan for selected open security findings or bugs. Produces a fix plan and waits for approval; fixes only after approval.
argument-hint: <finding IDs, e.g. SEC-003 BUG-002>
disable-model-invocation: true
---

# /fix-findings

1. Read the named entries in `docs/quality/SECURITY_AUDIT.md` / `BUG_TRACKER.md` and the affected code. Re-validate each finding (still reproducible?). If not reproducible, propose a status change and ask; never decide silently.
2. Prioritise: Critical/High and life-safety first.
3. For each: root cause, minimal fix, files, new regression test that fails before and passes after, verification procedure, risk of side effects.
4. Save the plan as a draft iteration via the `/feature` conventions (`docs/prompts/drafts/ITERATION_NNN_fix_<slug>.md`) and wait for `APPROVE ITERATION_NNN`.
5. After implementation, **retest independently** (`security-auditor` for security findings) and only then move status Fixed → Verified with evidence. Never mark Verified without a passing retest.
