# Bug Tracker (functional bugs; security issues go to SECURITY_AUDIT.md)

Status: Open · Confirmed · In Progress · Fixed · Verified · Won't Fix. A fix needs a regression test that failed before and passes after.

| ID | Title | Severity | Component | Found in | Status | Regression test |
|---|---|---|---|---|---|---|
| QA-001 | Acceptance criterion 2 not demonstrated: no GCC-PHAT test at +10 dB for the 0.1-sample bound, no −10…+10 dB sweep, no error-vs-SNR curve artefact | Medium | tests/test_gccphat.py | ITERATION_001 | Open | — |
| QA-002 | No eval regression-guard test (baseline + tolerance) required by criterion 3 | Medium | tests / scripts | ITERATION_001 | Open | — |
| QA-003 | z<0 constraint in the least-squares refinement untested (mutation: raise z upper bound to +20 → 79 tests still pass); coplanar test has an `if DETECTED` guard that can pass vacuously | Medium | localization/tdoa.py, tests/test_pipeline.py | ITERATION_001 | Open | — |
| QA-004 | PSR gate and `min_pairs` untested in isolation (mutations `psr_min=-1e9`, `min_pairs=1` survive) | Low | localization/pipeline.py | ITERATION_001 | Open | — |
| QA-005 | E2E does not assert ellipsoid, cloud, sensors, waveform/spectrum or QC panels; coplanar warning not shown in any API/UI test | Medium | frontend/e2e | ITERATION_001 | Open | — |
| QA-006 | No zero-phase filter test; no QC clipping/NaN/SNR-proxy unit tests | Low | signal/ | ITERATION_001 | Open | — |
| QA-007 | No JSON-Schema validation of the result; only 2 error codes tested over HTTP | Low | api/ | ITERATION_001 | Open | — |
| QA-008 | Inconsistent error body shapes (pydantic 422 `{"detail":[...]}` vs typed `{"code","message"}` vs `{"detail":{"code"}}`) | Low | api/app.py | ITERATION_001 | Open | — |
| QA-009 | "≈0.25 s per analysis" timing not backed by a recorded measurement; peak memory not measured | Low | docs | ITERATION_001 | Open | — |

Entry template: steps to reproduce, expected vs actual, environment/commit, suspected cause, fix commit.
