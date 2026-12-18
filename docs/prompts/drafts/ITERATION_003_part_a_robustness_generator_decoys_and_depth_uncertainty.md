---
iteration: 003
title: Part A robustness - harmonic-comb investigation, generator-only decoys, position sweep, depth-uncertainty UI, external-file check
status: DRAFT
created: 2026-12-18
author: unconfirmed
prd: FR-LOC-010, FR-LOC-011, FR-UI-002 (partial), FR-EVAL-002 (partial)
---

# ITERATION_003 - Part A robustness (Part A only; structural assessment is out of scope)

## 1. Feature objective
Close the gaps a developer-supplied external test file exposed, **without changing the localization algorithm** (`src/subsurface/localization/` and `signal/` stay byte-identical). The file (`part_a_victim_localization_test.npz`, generated with ChatGPT, 6 geophones, 48 kHz, 3 s, buried knock at (2.1, 1.7, -3.0) m plus background and a generator hum) is **synthetic and not real field data**.

## 2. Verified facts (run today with the current system, HEAD 941dd5b)
- The file parses with the existing loader. Analysis: CANDIDATE in all three modes; estimate (2.137, 1.744, -3.049) m, error 0.075 m, fitted speed 3003 m/s, chi2/dof 0.02, 0.07 s. Knock times found 0.57 / 1.27 / 2.08 s against stated 0.55 / 1.25 / 2.05 s. 6 narrow lines at 49-150 Hz were suppressed.
- 90% region semi-axes 0.137 / 0.184 / 1.475 m: depth is the weakest coordinate. The UI already prints them in one small grey line; it does not warn that depth is much less certain.
- `harmonic_comb_in_source` fails (comb 11.9 >= 6) although the source IS a knock. It is an info test and does not affect the verdict. Unknown: why a beam of a true knock keeps a strong comb (hum leakage past the notch, the knock train's own harmonics at 1.4 Hz spacing, or the 6-sensor geometry). Needs investigation before it is shown to rescuers as "engine-like".
- The file's layout (6 sensors, 48 kHz, 3 s) is outside the 8-sensor 4 kHz training domain; the system resampled it and printed the caution (SEC-027). That is correct behaviour, but it means the detector score on this file is outside its evaluated conditions.

## 3. Functional requirements
FR-1 **Comb investigation.** A script `scripts/investigate_comb.py` reports, for the external file and for 100 generated knock cases and 100 generator-only cases: comb strength on (a) raw channel, (b) after line suppression, (c) the beam; and which fundamental. Output a short table in `docs/quality/ENGINEERING_VALIDATION.md`. Decide from the data whether `harmonic_comb_in_source` should be reworded, thresholded differently, or hidden; **do not change what it does to the verdict** unless the data supports it and a test pins it.
FR-2 **Generator-only decoys in the file's own geometry.** Build (offline, deterministic, in a test helper, not committed audio) generator-only recordings with the external file's 6-sensor layout, 48 kHz and 3 s, at several hum strengths and fundamentals (30-120 Hz), with and without background noise. Expected: NO_CANDIDATE, never CANDIDATE. Report n and the Clopper-Pearson upper bound; failures are reported honestly, not tuned away.
FR-3 **Position and depth sweep.** Generate knocks in the 6-sensor layout over a grid of horizontal positions (inside and at the edge of the sensor footprint) and depths 2-8 m, multiple seeds. Report CANDIDATE rate and 3-D / horizontal / depth error (median, p90, max) per depth band, and 90%-region coverage. Do not tune detector or localizer on this sweep; it is evaluation data.
FR-4 **Depth-uncertainty UI** (also delivered by the draft ITERATION_004 FR-8 if that is approved first; then this item is skipped). When the region's depth semi-axis exceeds 3x the larger horizontal semi-axis (or exceeds 1 m), show a clearly visible warning line "Depth is much less certain than horizontal position (+/- X m)"; show the three semi-axes in labelled form; keep "candidate for rescuer verification" wording. Add a Playwright assertion.
FR-5 **Wording guard.** A unit/e2e test that no UI or API text contains "confirmed victim", "victim detected" or "confirmed" as a claim about a candidate.
FR-6 **External-file regression.** Keep a **generated** (not the ChatGPT file) 6-sensor fixture test: since the supplied file is third-party, it is NOT committed unless the developers confirm they own it and want it in the repo (default: not committed; tests regenerate an equivalent in code).
FR-7 **Docs.** Update `CODEBASE_GUIDE.md`, `Project_Status.md`, `TEST_REPORT.md`; record any decision (D-016...) about the comb test.

## 4. Non-functional
Offline; no new dependencies; no change to `localization/` or `signal/` (verify by `git diff` empty); all tests deterministic; results synthetic, never presented as validated field performance.

## 5. Out of scope
Real through-rubble data, P2P sync, Part B, retraining the detector (unless FR-2/3 show a defect and the developers approve a follow-up), EVAL_REPORT.md.

## 6. Affected files
New: `scripts/investigate_comb.py`, `tests/test_robustness.py`, a helper in `src/subsurface/detection/` or `tests/` for 6-sensor generator-only synthesis. Changed: `frontend/src/main.ts`, `frontend/e2e/localization.spec.ts`, docs. Possibly `analyze.py` wording of the comb test only.

## 7. Acceptance criteria
1. FR-1 table exists with n; the comb test wording matches what the data shows.
2. FR-2: number of generator-only decoys, CANDIDATE count and upper bound reported; target 0 false alarms (a target, not a claim); any failure listed with its parameters.
3. FR-3: sweep table by depth band with error and coverage; target depth 2-8 m horizontal error < 0.5 m and 90% coverage >= 80% on synthetic data (targets, reported as measured).
4. FR-4 and FR-5 pass in Playwright/pytest.
5. `git diff` of `src/subsurface/localization` and `signal` is empty; all earlier tests still pass; ruff clean; independent security-auditor and qa-engineer passes done; offline run done.

## 8. Questions for the developers (defaults used if unanswered)
- Q1: May the ChatGPT-generated file be committed as a test fixture? Default: no, regenerate in code.
- Q2: If generator-only decoys in the 6-sensor layout produce CANDIDATE, may we retrain the detector with that geometry (new iteration), or only report it? Default: report only.
- Q3: Should the comb test stay informational? Default: yes.
