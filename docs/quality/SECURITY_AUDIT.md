# Security Audit Register

No application code exists, so no code finding is recorded. Setup-level observations are in `INITIAL_REPOSITORY_AUDIT.md` (R1 public repo, R2 scanners missing).

## Lifecycle
DISCOVER → DOCUMENT → VALIDATE → PRIORITIZE → PLAN FIX → APPROVE → IMPLEMENT → RETEST → CLOSE

- Severity: Critical · High · Medium · Low · Informational.
- Status: Open · Confirmed · In Progress · Fixed · Verified · Accepted Risk · False Positive.
- Critical/High (including life-safety) block the release of the affected feature until resolved or explicitly reviewed by both developers.
- Never mark Fixed→Verified without an independent retest. No agent may dismiss a finding; only a developer may set False Positive / Accepted Risk, with a written reason. The auditor never edits code.

## Scanners (install per developer machine; absent tools are reported, not skipped silently)

| Tool | Purpose | Offline note |
|---|---|---|
| gitleaks | secrets in history/tree | local, offline |
| semgrep | static analysis | needs a locally stored ruleset offline |
| bandit | Python security lint | local |
| pip-audit | Python advisories | needs network or a cached advisory DB |
| npm audit | JS advisories | needs network |
| trivy fs | dependency/licence scan | needs a pre-downloaded DB offline |

## Finding template

```
### SEC-NNN — <title>
Category · Severity · Status · Component · File:line · Discovered in ITERATION_NNN
Description · Evidence · Reproduction · Impact · Remediation · Verification procedure
```

## Findings

(none)
