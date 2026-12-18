# SUB-SURFACE: Evaluation of Part A (through-debris life localization)

> **Read this first.** Everything below was measured on **synthetic data**: an 8-sensor (or 6-sensor) geometry simulated by our own forward model, with airborne audio clips from ESC-50 used as stand-in sources and clutter. **No real through-rubble recording was used.** These numbers are engineering evidence for a decision-support prototype, not a certified safety assessment and not a prediction of field performance. A "candidate" is for rescuer verification, never a confirmed finding.

Scope: Part A only (localization + knock-vs-clutter decision + the viewing UI). Part B (structural bearing capacity) and P2P squad sync are **not** implemented and are not evaluated here.

## 1. Summary against the stated targets

| Target (problem statement / project) | Measured here | Status |
|---|---|---|
| Localize at 2-8 m depth | Synthetic sources at 2-8 m depth, x,y within +/-8 m | Measured (synthetic) |
| Work at -5 to -10 dB SNR | Median horizontal-plus-depth error 0.04-0.53 m across noise types at -5/-7.5/-10 dB (section 3); detection 97-100% | Met on synthetic data |
| Zero false alarms on the generator decoy | 0/150 generator-comb decoys and 0/100 noise-only records flagged as a candidate in every mode (95% upper bound 2.4%) | Met on our own generator decoy; **not shown on the organizers' blind decoy** |
| False alarms on other coherent clutter (ESC-50: engines, saws, rain, ...) | strict 12/400, balanced 16/400, default `recall` mode **134/400 (33.5%)** | Not zero; the default mode lets about a third of this clutter through |
| Higher recall than the plain localizer baseline | Equal, not higher, once a hit must be near the buried source (section 4) | **Not met** |
| No network dependency | Tests, UI tests and the live server ran under an outbound-deny sandbox; no external URL in the built UI | Met (sandbox, not a physically switched-off network) |
| Real-world validation | None | **Not established** |

## 2. Data, splits and honesty rules
- **Forward model:** straight rays, homogeneous wave speed 3000 m/s, point source, independent noise per channel. The generator and the analysis share the same physics, so results are an upper bound on real performance.
- **Knock sources:** band-limited synthetic taps, and real knock-like ESC-50 clips (door knock, mouse click, keyboard, footsteps) placed as a coherent point source. **Clutter:** 16 ESC-50 classes (engine, vacuum cleaner, chainsaw, rain, helicopter, ...) and a synthetic harmonic generator comb, also placed as coherent point sources. ESC-50 is licensed CC BY-NC, so the audio is not in the repository.
- **Splits (never mixed):** ESC-50 folds 1-3 train the detector, fold 4 sets the thresholds, **fold 5 is evaluation only**. The localizer's uncertainty scale was calibrated on seeds 0-99 and checked on disjoint seeds 50000+. No blind-test data was ever seen or used for tuning (it exists only at the live test).
- **Process caveat:** the three operating points and the beam-strength bins were chosen iteratively. We cannot rule out that fold-5 results influenced those design choices, so treat fold-5 numbers as a development estimate, not a blind test.
- Every rate is shown with its denominator n. Intervals are 95% Clopper-Pearson.

## 3. Localization accuracy (ITERATION_001; 100 held-out cases per row)
Source: `docs/quality/eval_iter001_heldout.json`. Error = distance between the estimate and the true source in 3-D.

| Condition | Detection | Median error (m) | p90 (m) | Max (m) | 90% region coverage |
|---|---|---|---|---|---|
| -5.0 dB white | 100% | 0.19 | 0.38 | 0.59 | 92% |
| -5.0 dB flood | 100% | 0.13 | 0.28 | 0.43 | 99% |
| -5.0 dB generator | 100% | 0.04 | 0.10 | 0.22 | 100% |
| -7.5 dB white | 100% | 0.26 | 0.55 | 0.80 | 80% |
| -7.5 dB flood | 100% | 0.18 | 0.38 | 0.59 | 90% |
| -7.5 dB generator | 100% | 0.05 | 0.12 | 0.26 | 100% |
| -10.0 dB white | 97% | 0.53 | 1.42 | 2.16 | 66% |
| -10.0 dB flood | 100% | 0.30 | 0.60 | 0.96 | 84% |
| -10.0 dB generator | 100% | 0.07 | 0.15 | 0.36 | 100% |
| -5 dB white, true speed -10% | 100% | 0.14 | 0.32 | 0.61 | 94% |
| -5 dB white, true speed +10% | 100% | 0.19 | 0.42 | 0.66 | 92% |

What this shows and what it does not:
- Typical error is a few decimetres on synthetic data, growing at -10 dB white noise (median 0.53 m, p90 1.42 m, max 2.16 m).
- **The 90% uncertainty region is not a guarantee.** One global scaling factor gives about 90% pooled coverage but 66% for -10 dB white noise (too small there). Depth is the least certain coordinate: on a flat array the depth is ambiguous, and the UI warns when the depth half-extent exceeds 1 m or 3x the horizontal one.
- Noise-only records (no source): 0/300 false detections by the localizer alone.
- A noise-free recording is recovered within 1 cm (unit test), which checks the algorithm, not the real world.
- GCC-PHAT delay error (`gcc_phat_error_vs_snr.json`, broadband SNR, 100 cases per row):

| SNR (dB) | median error (samples) | p90 (samples) | within 0.1 sample |
|---|---|---|---|
| -10 | 0.116 | 0.310 | 0.45 |
| -5 | 0.057 | 0.145 | 0.79 |
| 0 | 0.036 | 0.082 | 0.97 |
| 5 | 0.026 | 0.058 | 1.00 |
| 10 | 0.022 | 0.050 | 1.00 |

## 4. Knock-versus-clutter decision (ITERATION_002; held-out ESC-50 fold 5)
Source: `docs/quality/eval_iter002_test.json` (1,100 cases: 450 knock cases, 650 decoys). Three operating points: `strict`, `balanced`, `recall` (default).

A **hit** below means a CANDIDATE verdict. **Near** means the candidate is also within 1.5 m of the buried source (a candidate that locks onto a second source does not count).

**Knock in flood noise only (n = 50 per SNR)**

| SNR | localizer alone, near | strict, near | balanced, near | recall mode, near |
|---|---|---|---|---|
| -5.0 dB | 50/50 (93%-100%) | 45/50 (78%-97%) | 49/50 (89%-100%) | 50/50 (93%-100%) |
| -7.5 dB | 50/50 (93%-100%) | 36/50 (58%-84%) | 45/50 (78%-97%) | 50/50 (93%-100%) |
| -10.0 dB | 50/50 (93%-100%) | 1/50 (0%-11%) | 11/50 (12%-36%) | 50/50 (93%-100%) |

**Knock with a second coherent source present (n = 100 per SNR)**

| SNR | localizer alone, near | strict, near | balanced, near | recall mode, near |
|---|---|---|---|---|
| -5.0 dB | 69/100 (59%-78%) | 44/100 (34%-54%) | 48/100 (38%-58%) | 67/100 (57%-76%) |
| -7.5 dB | 59/100 (49%-69%) | 32/100 (23%-42%) | 40/100 (30%-50%) | 56/100 (46%-66%) |
| -10.0 dB | 48/100 (38%-58%) | 12/100 (6%-20%) | 16/100 (9%-25%) | 47/100 (37%-57%) |

Reading the tables:
- In plain flood noise the `recall` mode keeps every knock the localizer finds (50/50 at all three SNRs). `strict` and `balanced` lose weak knocks (strict 1/50 at -10 dB).
- With a second source present, the localizer alone is **correct** in 69/59/48 of 100 cases (-5/-7.5/-10 dB), not the 91/88/78 it reports as detections, because many of its detections lock onto the wrong source. Recall mode is correct in 67/56/47: **level with the baseline within the intervals, not higher.** Our target of higher recall is not met.

**False alarms (decoys; n shown, 95% upper bound for the CANDIDATE rate)**

| Decoy type | n | localizer alone | strict | balanced | recall mode |
|---|---|---|---|---|---|
| noise only | 100 | 0/100 | 0/100 (3.6%) | 0/100 (3.6%) | 0/100 (3.6%) |
| synthetic generator comb | 150 | 0/150 | 0/150 (2.4%) | 0/150 (2.4%) | 0/150 (2.4%) |
| ESC-50 coherent clutter | 400 | 311/400 | 12/400 (5.2%) | 16/400 (6.4%) | 134/400 (38.4%) |
| all decoys | 650 | 311/650 | 12/650 (3.2%) | 16/650 (4.0%) | 134/650 (23.9%) |

- The generator comb is rejected by the localizer stage (a stationary comb does not give a coherent impulsive source after line suppression), so that result says little about the trained detector.
- Clutter classes most often passed in recall mode: pouring_water 21/30, hand_saw 20/40, train 15/27, crackling_fire 14/21. Per-class counts for all 16 classes are in the JSON (`clutter_false_alarms_by_class`).
- Error of accepted knocks: median 0.15 m (strict), 0.23 m (recall mode), but recall mode's p90 is 2.19 m and the maximum 16.7 m, from locking onto a second source.
- The detector's score is a model output on synthetic + ESC-50 data. It is **not** a calibrated probability.

## 5. One external test file
A developer generated `part_a_victim_localization_test.npz` with ChatGPT (6 geophones, 48 kHz, 3 s, buried repeated knock at (2.10, 1.70, -3.00) m, background noise and a generator hum). It is synthetic, from a third party, and a single position, so it is a sanity check, not a measurement.
- Result in all three modes: CANDIDATE at (2.137, 1.744, -3.049) m, **3-D error 0.075 m**, fitted speed 3003 m/s, chi2/dof 0.02, analysis time 0.07 s; knock times found at 0.57 / 1.27 / 2.08 s against the stated 0.55 / 1.25 / 2.05 s; 6 hum lines at 49-150 Hz suppressed.
- 90% region semi-axes 0.14 / 0.18 / 1.47 m: depth is much less certain than the horizontal position; the UI shows this warning.
- The system warned that this layout and sampling rate are outside the evaluated conditions (it resampled 48 kHz to 4 kHz).
- The `harmonic_comb_in_source` info test flagged the file (comb strength 11.9 against a threshold of 6) even though it is a knock. That test is informational and does not decide the verdict; its meaning for a true knock is under investigation (draft ITERATION_003).

## 6. Software verification
- 174 Python tests, 22 unit tests (UI logic), 9 browser tests, lint clean; the browser tests block all non-loopback requests and assert none were made.
- Independent read-only reviews were run by separate reviewer agents on each iteration; findings and their status are in `docs/quality/SECURITY_AUDIT.md` (SEC-001 to SEC-032) and `docs/quality/BUG_TRACKER.md` (QA-001 to QA-020). Reviewer agents are model output, not a human audit.
- The newest UI iteration (ITERATION_004: answer banner, map and depth view) has had both independent reviews. Security: no Critical or High; one Medium (the per-sensor arrival labels are modelled from the estimate, not measured) plus Low items. QA: two Medium findings (same arrival-label wording; after an API error the old map stays on screen), a probable Medium (labels can cover the target marker on narrow canvases), and several Low. Its mutation testing found 29 of 66 mutants of `layout.ts` surviving, i.e. gaps in test coverage (for example the depth-warning thresholds). **None of these fixes are applied yet**, so ITERATION_004 is not marked COMPLETED.
- Speed was not benchmarked rigorously. The ITERATION_001 evaluation recorded a median of about 1.1-1.3 s per full localization (one machine, `eval_iter001_heldout.json`), and the external test file took 0.07 s.

## 7. What is not claimed
- No performance on real rubble, real geophones, layered or anisotropic media, multiple victims, or moving sources.
- No result on the organizers' blind generator decoy or blind recordings.
- The default `recall` operating point accepts about a third of coherent environmental clutter as candidates; use `balanced` or `strict` when false alarms cost more than a missed knock.
- Position estimates are model-based. Depth in particular must be verified on site.

## 8. Reproduce
```bash
# one-time, offline once ESC-50 is in data/raw (not committed; CC BY-NC)
uv run python scripts/build_clip_bank.py
uv run python scripts/train_detector.py          # about 90 s; thresholds from fold 4 only
uv run python scripts/eval_detection.py --out docs/quality/eval_iter002_test.json --force   # fold 5, about 2 min
uv run python scripts/eval_localization.py --cases 100 --noise-only-cases 100 --seed-offset 50000 --out docs/quality/eval_iter001_heldout.json
uv run pytest && (cd frontend && npm test && npm run e2e)
```

Related files: `docs/quality/ENGINEERING_VALIDATION.md` (full narrative), `docs/quality/TEST_REPORT.md`, `docs/quality/SECURITY_AUDIT.md`, `docs/quality/BUG_TRACKER.md`, `docs/development/DECISIONS.md`, `docs/quality/screens/` (screenshots).
