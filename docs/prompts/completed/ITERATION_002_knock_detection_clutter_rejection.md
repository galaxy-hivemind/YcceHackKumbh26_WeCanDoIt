---
iteration: 002
title: Trained knock detector + generator/clutter decoy rejection, integrated into the running localization website
status: COMPLETED
created: 2026-12-18
author: unconfirmed
prd: FR-LOC-010, FR-LOC-011, FR-LOC-013 (simple form), FR-UI-002 (partial), FR-EVAL-002 (partial)
---

# ITERATION_002 — Knock detection and decoy rejection (Part A only)

## 1. Feature objective
Given a multi-channel recording, the system must (a) find *when* a buried knock happened, (b) say "survivor candidate" only when a coherent impulsive source is present, and (c) say "no survivor" with a stated reason for an empty-rubble generator decoy or environmental clutter. The result is shown on the already-running offline website, with presets for "buried knock", "generator decoy" and "real clutter". Target: higher recall on weak knocks, and zero false alarms on decoys (a target until measured; the number of decoys tested is always reported next to the rate).

## 2. Existing context (verified in the repo)
ITERATION_001 (status VERIFYING) provides: synthetic generator, GCC-PHAT, closure consistency, grid + Gauss-Newton TDOA, FastAPI, Three.js UI. Today's "decoy rejection" is only a side effect of the PSR gate; there is no time-domain detector. In the generator, noise is independent per channel (a real generator is one coherent source).
Data on disk (git-ignored, `data/raw/`): ESC-50 (2000 clips, 5 s, 44.1 kHz, 5 official folds, CC BY-NC). UrbanSound8K and CODEBRIM are only partly downloaded and are **not needed** for this iteration (CODEBRIM is images for defects = out of scope).
Installed: NumPy, SciPy, PyWavelets. **Not installed: scikit-learn, torch.** This iteration adds **no new dependency**.

## 3. Honest framing about "training"
- Source *localization* is physics (TDOA); there is no public training data for it. It is not trained.
- What we train is a **small NumPy-only classifier** (logistic regression, optionally a 1-hidden-layer network) on per-window features, to answer "does this window contain a knock-like transient or only clutter?".
- Weights are stored as `.npz` (loaded with `allow_pickle=False`), tiny, deterministic, trained offline in about a minute.
- Real ESC-50 clips are single-channel airborne audio. They are used as (i) clutter/decoy sound and (ii) real knock-like waveforms (e.g. `door_wood_knock`, `mouse_click`, `keyboard_typing`, `clock_tick`) as source signals, propagated through the synthetic multi-sensor geometry. They are not real through-rubble recordings. No claim about real-world accuracy.

## 4. Functional requirements
1. **Dataset builder** (`src/subsurface/detection/dataset.py`): builds multi-channel windows from the synthetic geometry with ground truth.
   - Positives: a knock source (synthetic tap model *and* ESC-50 knock-like clips) at depth 2–8 m, SNR drawn from −12…0 dB.
   - Negatives: (a) noise only (white, flood); (b) the generator decoy as a **coherent point source** (50/60 Hz harmonic comb with engine roughness) at a random place; (c) ESC-50 clutter classes (engine, vacuum_cleaner, washing_machine, chainsaw, hand_saw, pouring_water, rain, water_drops) as coherent point sources; (d) clutter plus a knock present (a knock must still be found).
   - Split by **ESC-50 folds**: train on folds 1–3, tune thresholds on fold 4, report on fold 5. Never tune on fold 5 and never on blind-evaluation data.
2. **Features** (`features.py`): per window, computed from the band-passed channels: crest factor, kurtosis, spectral flux, band-energy ratios, harmonic-comb score (strength of peaks at integer multiples of a fundamental), stationarity (variance of band energy over sub-windows), and cross-channel coherence statistics (median PSR over pairs, fraction of pairs passing the existing gate).
3. **Detector** (`detector.py`): NumPy logistic regression, weights in `models/knock_detector_v1.npz` produced by `scripts/train_detector.py` (seeded, deterministic). Outputs a per-window score and a time-localised event list.
4. **Decoy tests** (`decoy.py`) with per-test evidence, shown to the user:
   harmonic comb (stationary, 50/60 Hz multiples), stationarity, no coherent impulsive event, localization outside the allowed volume (outside 0.5–15 m depth or outside the sensor-array margin), inconsistent delays (reuses ITERATION_001 gates).
5. **Pipeline integration**: slide windows over the recording → detector → run the existing GCC-PHAT/TDOA only on the detected event windows (concatenated) → apply decoy tests → verdict `CANDIDATE` or `NO_SURVIVOR_SIGNAL` with reasons. **Status naming:** this iteration uses `CANDIDATE` for a positive (decision SEC-004; to be confirmed, see Q1). Existing `NO_DETECTION`, `INSUFFICIENT_DATA`, `INVALID_INPUT` stay.
6. **API**: extend `POST /api/synth` with `scenario` = `buried_knock | generator_decoy | esc50_clutter | noise_only`; `POST /api/localize` returns detector score timeline, decoy-test evidence and verdict. One uniform error shape (QA-008) for new endpoints.
7. **UI** (existing page): scenario selector, score timeline with detected event marked, decoy-test checklist (pass/fail with reason), verdict badge, not-certified notice. Works offline.
8. **Evaluation** (`scripts/eval_detection.py`, fold-5 only): recall vs SNR (−5, −7.5, −10 dB) with n; false-alarm rate on decoys with n and a 95 % upper bound (rule of three or Clopper–Pearson); ROC on the tuning fold; comparison against the **ITERATION_001 pipeline alone** on the same cases; localization error on detected events. Written to `docs/quality/eval_iter002_*.json`, which the script never overwrites silently.

## 5. Threshold policy (fewer false alarms, higher recall)
Choose the detector threshold on the tuning fold as the most sensitive setting with **zero false alarms** on all decoys there. Report the resulting recall. If zero false alarms cost too much recall, report the ROC and let developers pick; no silent trade-off.

## 6. Non-functional
Offline, deterministic with seeds, no new dependencies, no pickle, weights load validated (shape/dtype/size), analysis of a 4 s recording well under 2 s (measured, not asserted), memory measured.

## 7. Out of scope
Structural assessment, void/entry/routing, shoring, defects (CODEBRIM), P2P sync, wavelet denoising, real through-rubble data, closing ITERATION_001's open security/QA items (tracked separately), UrbanSound8K (optional later; download unfinished).

## 8. Affected files (new/changed)
New: `src/subsurface/detection/{dataset,features,detector,decoy}.py`, `scripts/{train_detector,eval_detection}.py`, `tests/test_detection_*.py`, `models/knock_detector_v1.npz` (see Q2), docs. Changed: `src/subsurface/localization/pipeline.py` (integration only; GCC-PHAT/TDOA/consistency untouched), `src/subsurface/api/app.py`, `frontend/{index.html,src/main.ts,src/api.ts}`, e2e test, status docs.

## 9. Tests
- Unit: each feature on known signals (pure tone → comb score high; single impulse → crest/kurtosis high); detector deterministic; weights loader rejects bad files.
- Behaviour with ground truth: coherent generator decoy at several positions → no survivor; knock buried in generator hum → candidate with error within the stated bound; noise only → no survivor.
- Regression: the 115 existing tests and the ITERATION_001 baseline guard still pass; ITERATION_001 localization results are bit-identical on a fixed seed set.
- Held-out evaluation numbers come only from the script, never typed by hand.
- E2E (Playwright, network blocked): each scenario shows the expected verdict and reason text.

## 10. Quality gates and time
Hard time box requested: ~1 hour for working code and the running site (M1 dataset+features 15 min, M2 train+eval 15, M3 integrate 15, M4 UI+tests 15). **One hour will not cover** an independent security review, an independent QA pass, and docs polish. The iteration will therefore end at VERIFYING with those listed as open, not COMPLETED.

## 11. Acceptance criteria
1. Detector trains deterministically from `scripts/train_detector.py` and the weights file loads safely.
2. On fold 5: report recall at −5, −7.5, −10 dB and false-alarm rate on ≥ 200 decoy/clutter recordings, with n and confidence bounds. Target (not a claim): 0 false alarms; recall ≥ ITERATION_001 pipeline recall on the same cases.
3. Coherent generator decoys: every one yields `NO_SURVIVOR_SIGNAL` with the failing tests named.
4. A knock buried in generator/clutter noise is still found (recall reported).
5. ITERATION_001 localization numbers unchanged (fingerprint test) and all existing tests pass.
6. The website shows the four scenarios with verdict, evidence and the not-certified notice, offline.
7. Honest report: all numbers synthetic/ESC-50-mixed; no real through-rubble data.

## 12. Questions for the developers (defaults used if unanswered)
- Q1: Positive status name `CANDIDATE` instead of `DETECTED`? Default: yes.
- Q2: ESC-50 is CC BY-NC. Default: audio and trained weights stay **git-ignored** (weights regenerated by the script); only code and metrics JSON are committed.
- Q3: Start from the current branch `feat/victim-localization` on a new branch `feat/knock-detector`? Default: yes.
- Q4: Leave the uncommitted `pyproject.toml`/`uv.lock` (physics group) out of this work? Default: yes.

## Change log
- 2026-12-18: initial draft (REVIEW). Not approved. Awaiting `APPROVE ITERATION_002`.
- 2026-12-18: APPROVED by developer (exact `APPROVE ITERATION_002`; file unchanged on disk since REVIEW draft, mtime 17:25:01). Default answers Q1-Q4 accepted. Status -> IMPLEMENTING. Moved to approved/.
- 2026-12-18 (amendment, append-only): implementation deviated from section 4 items 1-5 because a per-channel sliding-window detector cannot see a -5..-10 dB knock. The detector classifies a delay-and-sum beam steered at the ITERATION_001 localization (D-011). Additions: per-beam-strength thresholds, three operating points (strict / balanced / recall) because one zero-false-alarm threshold lost most weak knocks (D-012), `CANDIDATE` verdict kept as in Q1. Not met as drafted: acceptance 2 target 'recall >= baseline on the same cases' holds only in recall mode for plain flood noise; second-source cases are lower. Status stays VERIFYING; security review, QA pass and docs polish remain open.
- 2026-12-18 (amendment, append-only): developer decided to rename the negative verdict `NO_SURVIVOR_SIGNAL` to `NO_CANDIDATE` (SEC-019). Earlier text in this file keeps the old name.

## Amendment 2026-12-18 (append-only): completion
Marked COMPLETED on the developer's instruction ("Mark COMPLETED"). Gates: tests pass (174 pytest, 4 Vitest, 6 Playwright, ruff clean); independent security review plus re-test (SEC-018..032) and independent QA pass (QA-010..020) done; docs updated; no-network run done under an outbound-deny sandbox, not a physically switched-off network. Caveats carried forward, not hidden: target "recall at least the ITERATION_001 baseline" is NOT met in plain counts and is level on correct-location counts; zero false alarms holds for noise and the generator decoy (0/250) but not for ESC-50 clutter (strict 3%, balanced 4%, default recall mode 33.5%); all data synthetic geometry + ESC-50 audio; no type checker configured; ROC on the tuning fold, uniform API error shape, memory measurement and SEC-009 remain open. Earlier text in this file keeps the old verdict name NO_SURVIVOR_SIGNAL (now NO_CANDIDATE, D-014).
