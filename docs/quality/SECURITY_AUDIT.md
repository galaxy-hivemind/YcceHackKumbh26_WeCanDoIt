# Security Audit Register

Code findings for ITERATION_001 are at the end of this file. Setup-level observations are in `INITIAL_REPOSITORY_AUDIT.md` (R1 public repo, R2 scanners missing).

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

---

## Findings — ITERATION_001 (independent review by the `security-auditor` agent, static, read-only; 2026-12-18)

The reviewer could not run code or scanners. No Critical or High finding. Statuses below are as of this commit; "Fixed" means changed and covered by `tests/test_security_hardening.py`, **not** independently retested (the lifecycle requires a second review before "Verified").

| ID | Severity | Title | Status | Change |
|---|---|---|---|---|
| SEC-001 | Medium | Unbounded CPU/memory in `localize` for validator-accepted inputs | Partly fixed at retest; gaps fixed afterwards as SEC-012/013 (re-retest pending) | channels ≤ 32, samples ≤ 300k, sensor coordinates ≤ ±200 m, solver grid/voxel×pair budget (`GRID_TOO_LARGE`), closure rounds ≤ 40, at most 2 concurrent analyses (503 `BUSY`) |
| SEC-002 | Medium | Upload cap enforced only after the whole body arrived | Verified (retest) | `Content-Length` over cap → 413 before parsing; chunked uploads refused (411). Residual: a client that lies about Content-Length is not stopped by this check |
| SEC-003 | Medium | dtype expansion and count-only store eviction | Partly fixed at retest; gaps fixed afterwards as SEC-012/013 (re-retest pending) | `.npy` header shape/dtype checked before allocation; recording store also capped at 256 MB |
| SEC-004 | Medium | Region and "DETECTED" shown as more certain than validated | Partly fixed | UI now says "model-based region, calibrated on synthetic data only, coverage 66–100 %"; synthetic best-case note shown. Still open: the badge still reads DETECTED (renaming left to the developers); the 0.17 factor shrinks the raw covariance (documented in D-009) |
| SEC-005 | Low | Host not validated (DNS rebinding); missing Origin allowed | Verified (retest) | exact Host allow-list (`127.0.0.1:8765`, `localhost:8765`). Missing Origin is still allowed for non-browser clients (by design). The allow-list pins port 8765 |
| SEC-006 | Low | Malformed `meta_json` gave an untyped 500 | Verified (retest) | typed `BAD_FILE_FORMAT`; id/type/unit lengths clipped |
| SEC-007 | Low | Unbounded amplitude → NaN/Inf → 500 | Verified (retest) | `|sample| ≤ 1e12` else `NUMERIC_RANGE` |
| SEC-008 | Low | Demo is a matched-model best case; depth/SNR range only a warning | Partly fixed | synthetic note added in UI. Open: demo cannot yet vary true velocity vs prior; no downgrade outside the validated range |
| SEC-009 | Info | CSP/header gaps | Partly fixed | `base-uri 'none'`, `form-action 'self'`, headers also on early/error responses. Open: inline styles still need `'unsafe-inline'` |
| SEC-010 | Info | Unescaped innerHTML fields (server constants today) | Verified (retest) | status, class name and QC flags now escaped. No e2e test with a hostile sensor id yet |
| SEC-011 | Info | Tests did not prove several claims | Partly fixed | new tests for each fix above. Open: `test_api.py` `or` assertion on band validation; forged-zip-header case |

Not covered by the review or by us: dependency advisories (no pip-audit / npm audit run), gitleaks (not installed), Starlette multipart/NaN behaviour (stated from framework knowledge, not exercised), the chunked-upload refusal against a real uvicorn.

### Retest (independent `security-auditor`, static, 2026-12-18)
No Critical or High. Verified: SEC-002, 005, 006, 007, 010. Partly fixed: SEC-001, 003 (see below), 004, 008, 009, 011 (as already documented). The retest also noted the regression tests would fail without their fixes, except that the semaphore/503 path and chunked/411 path had no test.

| ID | Severity | Title | Status |
|---|---|---|---|
| SEC-012 | Low | Header-only `.npy` check could be bypassed by a raw zip member named `data`; `sensor_positions` header unchecked | Fixed, re-retest pending: unexpected zip members refused, headers of `data` and `sensor_positions` checked before `np.load`, total elements capped (4M). Tests added |
| SEC-013 | Low | Grid budget ran after all pairwise GCC-PHAT; memory comment understated the peak | Fixed, re-retest pending: budget now checked before the GCC loop (test proves GCC is not called), `MAX_VOXEL_PAIRS` cut to 8M, comment corrected. Not measured: real peak RSS/time for a 32-channel upload |
| SEC-014 | Info | `testserver` in the production Host allow-list | Fixed: removed; tests inject the Host header |

Also added tests for the 503/`BUSY` path (slots not leaked), Host case/port/dot variants and `Origin: null`. The misnamed zip test was renamed to `test_oversized_uncompressed_member_rejected` (it checks the uncompressed-size cap, not a forged header). Still open: chunked/411 test and a real-uvicorn test, the `or` assertion in `test_api.py`, JSON bodies up to ~33 MB are read before validation (low impact).
