---
iteration: 001
title: Victim localization vertical slice (synthetic multi-channel waveforms → GCC-PHAT → 3D TDOA → probability cloud → 3D UI)
status: VERIFYING
created: 2026-12-18
author: unconfirmed
prd: FR-LOC-001..004, 006..012, 015; FR-UI-001/002/006 (partial); FR-OFF-001 (partial); FR-EVAL-002 (partial)
---

# ITERATION_001 — Victim localization, first vertical slice

## 1. Feature objective
A user opens the offline web UI, generates (or loads) a synthetic multi-channel recording with a known buried source, runs analysis, and sees: per-channel waveform/spectrum and QC flags, the estimated (x, y, z) with a credible region, a 3D probability cloud, the sensor array, and — when ground truth is known — the Euclidean error. Everything runs with the network disabled.

## 2. Existing project context
Repository has docs only (no `src/`, no `frontend/`, no `pyproject.toml`). Authoritative specs: `PRD.md` §8.1, §9.1, §15.1–15.3, §15.8; `docs/architecture/ARCHITECTURE.md`; decisions D-001 (stack) proposed. Local machine has Python 3.13, NumPy, SciPy, PyWavelets, FastAPI; Node 26/npm. Not installed: ObsPy, pytest status unknown (verify), Vite/Three.js (npm install needed at dev time; assets must be vendored into the built bundle).

## 3. Functional requirements
1. **Synthetic generator** (`src/localization/synth.py`): given sensor positions, source (x, y, z), velocity model, sample rate, source waveform, SNR (dB), noise type, seed → N-channel recording + ground-truth metadata. Travel time = ‖r−sᵢ‖/v (homogeneous first; layered velocity as an optional parameter). Noise types: white, band-limited "flood", and harmonic "generator" hum; SNR defined as band-limited signal power over noise power in-band (definition stated in code and report).
2. **Ingestion + validation** (FR-LOC-001/002): load recording (NPZ + JSON metadata, documented schema `schemas/recording.v1`), validate N ≥ 4, finite values, equal lengths, fs > 0, units, sensor geometry; geometry-quality indicator; coplanar-array depth-ambiguity warning.
3. **QC** (FR-LOC-003): per-channel clipping, NaN, flat-line, SNR estimate; flags returned with the result.
4. **Conditioning** (FR-LOC-004): zero-phase bandpass (configurable band).
5. **GCC-PHAT** (FR-LOC-006): pairwise delay with sub-sample interpolation, peak-to-sidelobe ratio, ±σ estimate.
6. **Consistency** (FR-LOC-007): triplet closure residuals, robust pair weights, pair rejection with reasons.
7. **TDOA solve** (FR-LOC-008/009): grid likelihood over (x, y, z) with velocity prior marginalised, refinement by nonlinear least squares; below-surface constraint (z < 0, depth = −z); returns estimate, covariance, credible region, normalised residual, status.
8. **Probability cloud** (FR-LOC-012): normalised voxel posterior; peak equals estimate.
9. **Status model** (FR-LOC-015): DETECTED | NO_DETECTION | INSUFFICIENT_DATA | INVALID_INPUT with explicit reasons; sensor-drop handling by re-solving on remaining channels.
10. **API**: `POST /api/synth`, `POST /api/recordings` (upload), `POST /api/localize`, `GET /api/results/{id}`; pydantic schemas; JSON-Schema export; typed errors.
11. **UI (minimal, FR-UI-001/002/006 subset)**: Three.js scene (sensors, estimate marker, credible-region ellipsoid, cloud points), waveform/spectrum panel for a selected channel, QC panel, result card with the not-certified notice, ground-truth overlay and error when available. No CDN/remote assets.
12. **Evaluation script** (`scripts/eval_localization.py`): seeded sweep over depth 2–8 m and SNR −5…−10 dB (plus a wider sweep), reports mean/median/p90/max Euclidean error (m) and coverage of the credible region; writes a Markdown/JSON report.

## 4. Non-functional requirements
Offline (no network calls; blocked-network test); deterministic with fixed seeds; analysis of a typical recording completes without freezing the UI (jobs off the request thread, progress reported); timing measured and recorded, no numeric target invented. Algorithm package has no web imports.

## 5. Architectural constraints
Per `ARCHITECTURE.md`: `src/signal`, `src/localization` pure packages; `src/api` FastAPI; `frontend/` TypeScript + Vite + Three.js. Raw inputs immutable; results carry input hash, parameters, software versions, seed. Straight-ray propagation (assumption A-4) recorded in results.

## 6. Affected files and modules (new)
`pyproject.toml`, `src/signal/*`, `src/localization/{synth,gccphat,tdoa,consistency,posterior,pipeline}.py`, `src/api/*`, `schemas/*`, `frontend/*`, `scripts/eval_localization.py`, `tests/**`, docs updates. No existing code is modified.

## 7. Implementation approach
Order: (a) project scaffold + test tooling; (b) synthetic generator with analytic travel times; (c) GCC-PHAT with known-delay tests; (d) TDOA solver tested noise-free; (e) posterior/uncertainty; (f) status and failure handling; (g) API; (h) UI; (i) e2e and offline test; (j) eval script and docs. Vertical tests at each step before moving on.

## 8. Data contracts
`Recording v1`: `{fs_hz, units, sensors:[{id, position_m:[x,y,z], type, sensitivity?}], channels: float array [N×T], start_time_utc, meta{}}`. `LocalizationResult v1`: `{status, reasons[], estimate_m:[x,y,z]|null, covariance_m2 3×3|null, credible_region{level, ellipsoid}, detection_confidence, pair_delays[{i,j,tau_s,psr,sigma_s,used}], residual, velocity_prior, cloud_ref, qc[], ground_truth?, error_m?, versions, seed}`. Frame: right-handed, metres, +Z up, surface at z = 0, sources at z < 0.

## 9. Error handling
Typed error codes for each invalid-input class; no partial results; solver non-convergence → INSUFFICIENT_DATA/failed status with reason; no silent fallbacks; API never returns stack traces.

## 10. Security requirements
Upload size and array-shape limits; NPZ loaded with `allow_pickle=False`; no `eval`/pickle; JSON validated by pydantic; bind to 127.0.0.1 by default; no CORS wildcard; generic error messages; dependencies pinned; secret-scan hook active. Security review by `security-auditor` before COMPLETED.

## 11. Test cases
- **Unit:** GCC-PHAT on known integer and fractional delays (SNR sweep −10…+10 dB, many seeds); filter zero-phase check; generator travel-time exactness; geometry validators; closure residual; solver exact recovery noise-free.
- **Integration:** synth → pipeline → result schema validation; sensor-drop behaviour; coplanar array warning.
- **Negative:** truncated/NaN/Inf/mismatched-length/oversize/pickle-containing NPZ; < 4 channels; fs ≤ 0; duplicate sensors; collinear array.
- **Engineering validation:** error distribution over seeded cases at SNR −5…−10 dB, depth 2–8 m; velocity-misspecification sensitivity table; credible-region coverage; all recorded in `docs/quality/ENGINEERING_VALIDATION.md`.
- **E2E (Playwright, network blocked):** generate → analyse → marker visible at expected screen/world position; displayed numbers equal API result.
- **Offline:** test that fails on any outbound connection during the e2e flow.
- **Performance:** timing and memory recorded with machine spec.
- **Regression:** `./scripts/check.sh` runs everything that exists.

## 12. Acceptance criteria
1. Noise-free synthetic case: estimate within 1 cm of ground truth.
2. GCC-PHAT recovers known delays within 0.1 sample at SNR ≥ +10 dB; error-vs-SNR curve produced.
3. Eval script reports the error distribution for SNR −5…−10 dB, depth 2–8 m (≥ 100 seeded cases, N sensors stated). **No pass threshold exists in the handbook**; this iteration records the baseline and sets a regression guard at baseline + tolerance. [REVIEWER: confirm whether you want an additional hard sanity bound, e.g. median error ≤ X m.]
4. Credible-region coverage reported next to its nominal level (no claim unless measured).
5. Every malformed-input fixture yields its distinct error code and no crash.
6. Coplanar array → depth-ambiguity warning shown in API and UI.
7. UI shows sensors, estimate, ellipsoid, cloud, waveform/spectrum, QC, and the not-certified notice; works with the network disabled.
8. All tests pass; lint/type checks pass; security review has no open Critical/High; docs updated.

## 13. Documentation requirements
`CODEBASE_GUIDE.md` (GCC-PHAT, TDOA, posterior, worked example, judge Q&A); `TEST_REPORT.md`; `ENGINEERING_VALIDATION.md`; `Project_Status.md`; `HANDOFF.md`; `DECISIONS.md` (SNR definition, velocity default, E2E tool); README run instructions.

## 14. Explicitly out of scope
Decoy/generator rejection (ITERATION_002); wavelet denoising (P1); multi-window fusion; live sensor stream; 3D rubble scene; defects; structural analysis; routing; P2P sync; real/ObsPy file formats; any claim about real-world accuracy.

## Assumptions made
A1 Source is a point source emitting an impulsive/burst waveform (PRD Q2 open). A2 Default velocity prior is a configurable range with the value and its source recorded as an assumption (not a verified material property). A3 Sensors are clock-synchronised. A4 Straight-ray propagation. A5 Sensor layout in the generator mixes surface and elevated/borehole positions so depth is observable; coplanar layout is tested as a warning case. A6 NPZ+JSON is our internal format until organisers specify the real one (Q1). A7 Frontend dependencies are fetched once with network at dev time and vendored into the offline bundle.

## Blocking questions (answer or accept defaults)
1. Source waveform: is "tap/burst" acceptable for the synthetic generator until organisers describe the real signal?
2. Playwright (needs a one-time browser download at dev time) for e2e — acceptable?
3. Do you want a hard sanity bound for median error (criterion 3), or baseline-and-regression only?

## Change log
- 2026-12-18: initial draft (REVIEW).
- 2026-12-18: APPROVED by developer (`APPROVE ITERATION_001`, file unchanged since REVIEW). Unanswered questions accepted as defaults: tap/burst synthetic source; Playwright for e2e; baseline + regression guard only. Status -> IMPLEMENTING.

- 2026-12-18: status set to VERIFYING after implementation; package named `subsurface` instead of `src/signal` (D-006); security review fixes applied (SEC-001..010). Not COMPLETED: see Project_Status.
