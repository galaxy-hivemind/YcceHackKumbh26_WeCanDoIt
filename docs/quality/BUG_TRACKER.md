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

## ITERATION_002 independent QA pass (2026-12-18, HEAD 9f0e5b5; qa-engineer, scratch-copy mutation testing)

6 of 11 deliberate breakages survived the first test set; after the fixes below all of them (and two more) are caught. "Fixed" means fixed by the developer-side session and checked by our own mutation run, not yet re-reviewed by the qa-engineer.

| ID | Title | Sev. | Status | Evidence |
|---|---|---|---|---|
| QA-010 | Recall counted any CANDIDATE, including locks onto a second source | Medium | Fixed | `eval_detection.py` adds `*_near` (error < 1.5 m); rerun reproduces all earlier counts; table in ENGINEERING_VALIDATION.md |
| QA-011 | ROC on the tuning fold and recall confidence bounds missing; recall not above baseline | Medium | Partly fixed | Recall intervals added (`lo95`/`hi95`). **ROC still open.** "Recall >= baseline" target stays unmet in plain counts, and is level with the baseline on correct-location counts |
| QA-012 | `det=None` tests could never fail | Medium | Fixed | Tests now use the real model; degenerate-beam headline asserted |
| QA-013 | `threshold_for`, bins, modes, L2, `decoy_clutter`, `/api/analyze` 503, upload, events/timeline, `knock_real` untested | Medium | Fixed | `tests/test_detection.py::test_qa013_*`; mutations b, e, k now caught |
| QA-014 | Line suppression, fold separation and end-to-end `_json_safe` untested | Low | Fixed | `test_qa014_*`; mutations c, g, j now caught |
| QA-015 | `analyze()` raised bare KeyError/ValueError on bad mode or ground truth | Low | Fixed | Typed `BAD_PARAMETER`; `test_qa015_*` |
| QA-016 | Very short recordings got a misleading "not knock-like" verdict | Low | Fixed | Under 1 s gives INSUFFICIENT_DATA; `test_qa016_*`. Layout mismatch (e.g. 4 of 8 sensors) is still only a warning, by design |
| QA-017 | `/api/analyze` error shapes inconsistent; missing bank used the wrong code | Low | Partly fixed | New `BANK_MISSING` code and test. **Uniform error shape still open (same as QA-008)** |
| QA-018 | Stale statements in status, audit and CLI help | Low | Fixed | Reconciled in this commit |
| QA-019 | "Deterministic" training is only deterministic to rounding (1.5e-15) | Info | Fixed (wording) | Stated in TEST_REPORT.md |
| QA-020 | The 326 MB memory figure is not reproducible; measured 504 MB in-process peak | Info | Open | Same gap as QA-009; no measurement script yet |
| QA-021 | ITERATION_004: arrival-order colours and "+x ms" are modelled but worded as measured | Medium | Fixed (not independently re-reviewed) | Same fix as SEC-033; unit and e2e tests on the wording |
| QA-022 | ITERATION_004: after an API error the old map and side view stay on screen | Medium | Fixed (not independently re-reviewed) | `clearMaps()`; e2e `after an API error the old map ... cleared` |
| QA-023 | ITERATION_004: coordinate / "90% region" labels can cover the target marker on narrow canvases; label block hid sensor S7 | Medium | Fixed (not independently re-reviewed) | `placeBlock()` (pure): on canvas, off the marker, fewest collisions with sensor squares and labels; Vitest at widths 240/280/330/700; screenshot re-checked by eye |
| QA-024 | ITERATION_004: text below the 12 px FR-7 floor | Low | Fixed | `MIN_FONT_PX` enforced in the label helper; Vitest checks every recorded font size |
| QA-025 | ITERATION_004: distance rings unexplained | Low | Fixed | Rings labelled in metres; legend entry added |
| QA-026 | ITERATION_004: depth-warning rule does not fail safe (NaN, zero horizontal extent) | Low | Fixed | NaN/Inf warns; horizontal floor 0.05 m; boundary tests |
| QA-027 | ITERATION_004: exaggeration disclosed only above 1.15x | Low | Fixed | Disclosed above 1.02x |
| QA-028 | ITERATION_004: side view draws sensors at installed heights; grey-beige mid colour | Low | Partly fixed | Caption already says "at their installed heights"; colour ramp now saturated (hue path gold-green-blue). **Open:** sensors are not snapped to the ground line |
| QA-029 | ITERATION_004: "-5" tick collides with the scale bar | Info | Open | Cosmetic |
| QA-030 | ITERATION_004: test gaps found by mutation testing (29 of 66 `layout.ts` mutants survived) | Medium | Fixed | New boundary, tilted-axis, fail-safe and wording tests; the 15 named mutations were re-run and all are now caught (see TEST_REPORT) |

Not verified by the QA agent: Playwright/Vitest/build (we ran them, see TEST_REPORT.md), the network-physically-off run, and whether fold-5 numbers influenced the choice of the three modes and the bin edges (design was iterative; the developers should state this when presenting).

## ITERATION_007 QA pass (2026-12-18, commit 101622b)
| ID | Finding | Sev | Status | Note |
|---|---|---|---|---|
| QA-031 | Integer beyond float range (10**400) in a vertex or a sheet value gave HTTP 500 | Medium | Fixed | `OverflowError` handled in `_num`, `check_value`, confidence check; tests |
| QA-032 | Sheet import could not be undone | Low | Fixed | One undoable log step; tests |
| QA-033 | API `confidence: true` coerced to 1.0 | Low | Fixed | Strict types; test |
| QA-034 | `/api/structure/scene` request-shape errors (both case and scene, bad seed) return pydantic's raw `detail` list, not `{code, message}` | Low | Open | Same behaviour as the Part A endpoints; not changed |
| QA-035 | `validate()` ran twice | Info | Fixed | Cached |
| QA-036 | `truth.assumptions` unvalidated | Info | Fixed | See SEC-043 |
| QA-037 | 11 of 31 mutations survived (R1 5 to 6, overlap tolerance 10x, seed ignored, hash ignores truth, AI over `edited`, lean-to angle, extent check, name check, ...) | Medium | Fixed | New tests; the four named mutations (R1 threshold, overlap tolerance, seed ignored, AI over edited) were re-run and are now caught. The other survivors have tests but were not re-mutated |
| QA-038 | Criterion 3 wording: is a first manual entry "edited"? | Info | Decided | `edited` = a person changed an AI value or an already-edited value; first entry and manual-over-manual stay `manual`. Pinned by test. **Developer may overrule** |
| QA-039 | Arch truth ("every voussoir critical") is not independently verified; flat-case truth and tests share `rest_model_falls` (partly circular) | Medium | Open | Needs the ITERATION_008 solver; QA hand-checked lintel, pancake, staged cavity and lean-to by moment arguments and a 30-seed comparison |
| QA-040 | 008: a block overlapping a neighbour's corner by less than 2 cm tolerances took the first accepted face normal (a side face), giving a spurious horizontal contact; a falling block was reported standing, status green (seeds 59 and 470 of the two-layer oracle piles) | High | Fixed | Contact normal is now the flattest accepted plane; regression tests. Remaining oracle misses 5 of 556 removals (120 piles), all within contact tolerance (QA-041) |
| QA-041 | 008: contact patches are grown by 2 cm, so overhang thresholds are non-conservative (0.519 m instead of 0.5 m on a 1 m block; ladder angle 1.4 to 2.1 degrees low; stack margin 0.24 against 0.2) | Medium | Open (documented limit) | Converges to the closed form as the tolerance goes to 0 (QA checked). Error scale about 2 cm per contact; matters most for blocks under 20 cm. To tune or shrink the patch with a civil engineer |
| QA-042 | 008: `risk` score not monotone in damage or confidence when the nominal friction is already below the intact-failure threshold (fallen mass is measured against an already-failing state) | Medium | Open | Status and p_keystone are monotone (0 violations in QA's runs); only the absolute risk value moved on the arch; rank effect not demonstrated. Already-unstable pieces are now forced red (SEC-053), which covers part of it |
| QA-043 | 008: reason text could say "Keystone in 100% of runs. No element loses support at typical friction" | Low | Open | p comes from runs where the intact scene fails |
| QA-044 | 008: the 60-element cap is not usable in time: 60 touching blocks are refused after about 90 s; a 24-block pile took about 69 s under load | Medium | Open (documented) | Refusal is clean. Practical scenes are 10 to 30 elements; a faster margin step or a lower cap is future work |
| QA-045 | 008: standing set is not monotone in friction on sliver scenes | Low | Open | Follows from QA-041 |
| QA-046 | 008: F1 = 1.0 is weak evidence: the trivial baselines "all red" and "supports something" score 0.74 and 0.80; the arch truth assumes friction up to 0.3 while evaluation samples 0.45 to 0.75 | Info | Documented | Treat as a smoke test; the closed-form tests carry the evidence |
| QA-047 | 008 mutation survivors: N_GEN, `_attached` ground, margin -x/-y directions, patch planarity tolerance, 5 cm boundary equality, grid lookup direction, a damage-table value | Medium | Open | Tests proposed by QA, not yet written |
| QA-048 | 009: a route about 0.25 m from a certain keystone was called `lower_risk_route` ("keeps clear") because the verdict only failed at exposure 0.5 | High | Fixed | Verdict is `lower_risk_route` only when exposure is 0 (every point at least 0.4 m from flagged elements); otherwise `no_lower_risk_route` with an exposure reason; test with a squeezed corridor |
| QA-049 | 009: a victim inside a block, or behind a thin wall, still got a route (zone radius ignored solids) | Medium | Fixed | Victim inside a block: `no_route`, "blocks would have to be removed"; zone cells need line of sight to the victim; tests |
| QA-050 | 009: voxel rounding is not conservative: a 0.57 to 0.59 m corridor passes a 0.6 m limit at 0.1 m voxels (up to one voxel optimistic) | Low | Open (documented) | UI says so; use 0.05 m voxels for tight gaps (costs time) |
| QA-051 | 009: weak tests (`assert narrow`, trivially true exposure comparison, ordering by construction) | Low | Fixed | Replaced with exposure x1.25 check, squeezed-corridor, steering and limit tests |
| QA-052 | 009: ranks 1 and 2 on the staged cavity are mirror routes with equal score (tie broken by order) | Low | Open | Acceptance "second is worse" holds only as "not better" on this scene; rank 1 is strictly better than rank 5 |
| QA-053 | 009: retreat check is a static width and height test, not a reverse-path search | Info | Documented | Cells are symmetric so the reverse path exists whenever the forward one does |
| QA-054 | 009: removal of blocks to dig a route and the synthetic drone-shot depth images were not built | Info | Deferred | See amendment to the approved prompt |
| QA-055 | 011: span axis chosen by the longer extent, so the staged roof (on walls 2.5 m apart along x) was modelled as a 4.4 m double cantilever | High | Fixed | Axis follows the spread of the supports; staged roof now spans wall to wall; test, hand strip check |
| QA-056 | 011: rescuer worst position not searched well (not above props or beside supports); shear and prop factors overstated up to 2x | High | Fixed | Positions include supports, props, +-0.15 m beside them, quarter points; each check is taken at its own worst position; brute-force comparison test |
| QA-057 | 011: uplift not flagged, a prop counted as taking tension | Medium | Fixed | See SEC-067 |
| QA-058 | 011: walls under the span not checked or warned about | Medium | Partly fixed | See SEC-065 |
| QA-059 | 011: adding a prop can lower the governing Factor (prop attracts load) and shear can fall when a prop adds a rescuer position | Low | Documented | Greedy accepts only improvements; the "never lowers" test covers bending only |
| QA-060 | 011: single support taken as fixed, not shown | Low | Fixed | Refused |
| QA-061 | 011: greedy search may not find the fewest props (3 cases checked against brute force: equal in 2, none reached in the third) | Info | Open | Not proven optimal |
| QA-062 | 011: the demo case where shoring matters needs a light long beam (timber, steel); generated cases have strong reinforced slabs (Factor 2.4 to 17 unshored) | Info | Documented | Tests build their own scenes |
| QA-063 | 013: fast mode gives no speed benefit; refined (200-run) timing not measured | Medium | Fixed (honesty) | Timing now 20 vs 200 runs in `eval_partb.json` and the report; staging is described as an earlier screen, not a cheaper answer (D-023). Prompt's "about one minute" is not met or needed: measured analysis is under a second on the staged scene |
| QA-064 | 013: a failure mid-run left partial data next to a plain FAILED badge | Low-Medium | Fixed | Badge says what is shown is partial or preliminary; e2e test forces a 500 on the refine call |
| QA-065 | 013: scene without beam or slab showed "Waiting" forever | Low | Fixed | Explicit message |
| QA-066 | 013: double-click guard untested | Low | Fixed | e2e double-click test: one run only |
| QA-067 | 013: demo test does not itself enforce a network-deny sandbox | Info | Documented | Test fails on any non-local request; the sandbox profile run is done separately |
| QA-068 | Medium | 010: pure noise passed the quality gate and produced a corrosion suggestion (corrosion rule needs one tile) | Fixed | Gate rejects noise (neighbour-difference ratio over 0.9; real tiles median 0.42, 99.9th percentile 0.95); tests incl. real-tile check |
| QA-069 | Low | 010: transparent PNG/WebP areas read as black | Fixed | Canvas filled neutral grey before drawing |
| QA-070 | Low | 010: 100-megapixel guard runs after decode | Open | Client-side only; header-size pre-check or resized decode not done |
| QA-071 | Info | 010: no accuracy measured separately for 75 to 149 or 151 to 192 tile photos; precision only measured near 150 tiles | Open | Documented; rule outside 75 to 192 tiles refuses |
| QA-072 | Info | 010: retraining determinism not re-run; split-leakage tests added (skip if CODEBRIM patches are absent) | Open | Recorded model checksum matches the evaluation JSON |
| QA-073 | Medium | 014: a body containing NaN or Infinity gave 500 (FastAPI echoed the input into the 422 answer); pre-existing, inherited by the new fields | Fixed | `RequestValidationError` handler answers location and message only; test |
| QA-074 | Low | 014: server does not require tile ids to equal the stride rule | Accepted | Ids only choose where to draw; local app |
| QA-075 | Medium | 014: evaluation script had no once-only guard for the test split | Fixed | See SEC-088 |
| QA-076 | Low | 014: `ruff format --check` reported a file | Open | Not identified; `ruff check` is clean |
