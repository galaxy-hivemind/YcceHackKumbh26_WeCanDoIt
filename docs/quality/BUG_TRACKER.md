# Bug Tracker (functional bugs; security issues go to SECURITY_AUDIT.md)

Status: Open · Confirmed · In Progress · Fixed · Verified · Won't Fix. A fix needs a regression test that failed before and passes after.

| ID | Title | Severity | Component | Found in | Status | Regression test |
|---|---|---|---|---|---|---|
| QA-001 | Acceptance criterion 2 not demonstrated: no GCC-PHAT test at +10 dB for the 0.1-sample bound, no −10…+10 dB sweep, no error-vs-SNR curve artefact | Medium | tests/test_gccphat.py | ITERATION_001 | Fixed (tests added; mutation re-check caught; not independently re-reviewed) | tests/test_qa_gaps.py::test_gcc_phat_accuracy_at_snr, scripts/gcc_snr_curve.py |
| QA-002 | No eval regression-guard test (baseline + tolerance) required by criterion 3 | Medium | tests / scripts | ITERATION_001 | Fixed (tests added; mutation re-check caught; not independently re-reviewed) | tests/test_eval_regression.py |
| QA-003 | z<0 constraint in the least-squares refinement untested (mutation: raise z upper bound to +20 → 79 tests still pass); coplanar test has an `if DETECTED` guard that can pass vacuously | Medium | localization/tdoa.py, tests/test_pipeline.py | ITERATION_001 | Fixed (tests added; mutation re-check caught; not independently re-reviewed) | tests/test_qa_gaps.py::test_refinement_never_returns_a_source_above_the_surface |
| QA-004 | PSR gate and `min_pairs` untested in isolation (mutations `psr_min=-1e9`, `min_pairs=1` survive) | Low | localization/pipeline.py | ITERATION_001 | Fixed (tests added; mutation re-check caught; not independently re-reviewed) | tests/test_qa_gaps.py::test_noise_only_is_stopped_by_the_psr_gate_itself, ::test_too_few_coherent_pairs_is_no_detection_not_a_guess |
| QA-005 | E2E does not assert ellipsoid, cloud, sensors, waveform/spectrum or QC panels; coplanar warning not shown in any API/UI test | Medium | frontend/e2e | ITERATION_001 | Fixed (tests added; mutation re-check caught; not independently re-reviewed) | frontend/e2e/localization.spec.ts (panel counts, flat-array test) |
| QA-006 | No zero-phase filter test; no QC clipping/NaN/SNR-proxy unit tests | Low | signal/ | ITERATION_001 | Fixed (tests added; mutation re-check caught; not independently re-reviewed) | tests/test_qa_gaps.py::test_bandpass_is_zero_phase, ::test_qc_flags_clipping_flatline_and_psd_ratio |
| QA-007 | No JSON-Schema validation of the result; only 2 error codes tested over HTTP | Low | api/ | ITERATION_001 | Fixed (tests added; mutation re-check caught; not independently re-reviewed) | tests/test_qa_gaps.py::test_result_json_schema_detected_and_not_detected, ::test_error_codes_over_http |
| QA-008 | Inconsistent error body shapes (pydantic 422 `{"detail":[...]}` vs typed `{"code","message"}` vs `{"detail":{"code"}}`) | Low | api/app.py | ITERATION_001 | Open | — |
| QA-009 | "≈0.25 s per analysis" timing not backed by a recorded measurement; peak memory not measured | Low | docs | ITERATION_001 | Open | — |

Entry template: steps to reproduce, expected vs actual, environment/commit, suspected cause, fix commit.

QA-008 (error body shapes) and QA-009 (timing/memory measurement) remain Open. QA-006 note: the first zero-phase test was too weak (a causal-filter mutation survived); it was replaced by a cross-correlation lag test that fails under that mutation.
