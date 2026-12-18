---
iteration: 006
title: Validate and calibrate Part A on real recordings (public data and a controlled field test)
status: DRAFT
created: 2026-12-18
author: unconfirmed
prd: FR-EVAL (evaluation on non-synthetic data), R-05, R-06
depends_on: ITERATION_005 (WAV/recording intake)
---

# ITERATION_006 - Find out how well Part A works on real recordings, and fix what the data shows (Part A only)

## 1. Problem
Every number we report so far comes from our own simulator (our forward model, with airborne ESC-50 clips as stand-in sources). The generator and the analysis share the same physics, so those numbers are a best case. **We do not know how accurate the system is on real data, and no honest claim of accuracy on real data can be made until it is measured.** This iteration is how we measure it, and then improve it only where the data justifies.

## 2. What we found about real data (web search 2026-12-18, standard mode; licences and file formats NOT verified)
- **No public dataset of buried-victim knocking through collapsed rubble was found.** Related published material exists (a USGS report on finding trapped miners with geophones and hammer taps; patents), but no downloadable multichannel recordings of that kind.
- Public datasets that are close in *physics* (multichannel ground vibration, known source positions) and need checking: a Vienna acoustic/seismic node-ring experiment (hammer beats at surveyed points, buried firecrackers) on the University of Vienna Phaidra repository; a Bavarian refraction geophone dataset with hammer sources and ground truth, reported as CC BY 4.0 on figshare; and large nodal-array datasets (Garner Valley, Newberry) with sledgehammer sources. These are soil or karst surveys, not rubble, so they test the physics and the ingestion, **not** the rubble case.
- Therefore the credible path to a real accuracy number is a **controlled field test of our own** (section 4), plus public data as an independent physics check.

## 3. Part 1 - public real-data check (needs the developers' permission to download)
FR-1 Ask first: list each candidate dataset with its licence, size and format; download only what the developers approve (CLAUDE.md: no downloads without permission; non-commercial or share-alike data stays out of the repository).
FR-2 A converter script per dataset (`scripts/convert_<name>.py`) that treats the files as **untrusted input** and writes our `recording.v1` NPZ plus a truth table (surveyed source and sensor coordinates). Converters never run at import time and are not part of the web app.
FR-3 Run the unchanged pipeline on those recordings, report localization error against the surveyed truth, and report honestly which assumptions break (wave speed, layering, geometry, sensor timing). Wave speed is **not** assumed to be 3000 m/s here; it is set from the dataset's documented speed and stated.
FR-4 Output: a table in `EVALUATION.md` (n, median, p90, max, 95% intervals) marked "real recordings, soil/geophone surveys, not rubble".

## 4. Part 2 - controlled field test (the developers collect the data)
FR-5 **Protocol document** `docs/quality/FIELD_TEST_PROTOCOL.md` (written in this iteration, plain language): equipment class (4-8 geophones or contact microphones into **one** multichannel recorder so clocks are shared), layout and how to measure positions (tape or total station; record the measurement error), how to place a known source (hammer tap or knock on a plate or pipe at measured positions and depths in soil, a rubble pile or under a slab), a **velocity calibration** shot, background-only recordings, and **decoys** (generator, footsteps, vehicle, rain, voices). Each recording gets a metadata file with true positions and conditions, written before analysis.
FR-6 **Two sets, fixed in advance:** a *calibration set* (used to set the wave-speed prior, check timing, and, if justified, fine-tune) and a *held-out test set* locked before anyone looks at results. No tuning on the test set (CLAUDE.md: never tune on blind evaluation data). Minimum sizes are a question for the developers (Q2).
FR-7 `scripts/eval_real.py`: runs the pipeline on every recording in a folder against its truth file, writes JSON and a markdown table (error median/p90/max, how often the 90% region contains the truth, false alarms on decoys, missed knocks), with 95% Clopper-Pearson intervals. It must refuse to report a number for a set smaller than a stated minimum, and print n next to every rate.

## 5. Part 3 - improvements allowed only if the data shows the need
Each is a separate, recorded decision with before/after numbers on the calibration set, then a single confirmation on the held-out set:
- wave-speed estimation from the calibration shot instead of a fixed prior;
- first-arrival picking or a different delay estimator if cross-correlation fails on real rubble (dispersive, multipath);
- per-channel gain and timing checks;
- inflating the uncertainty region for sensor-position error and unmodelled velocity structure (the current region is only calibrated on synthetic data);
- fine-tuning the knock-vs-clutter detector on real clips from the site (the current model was trained on airborne ESC-50 audio and has never seen ground-coupled data).
No promise is made that any of these will be needed or will work.

## 6. Success criteria (proposals, to be set by the developers; they are targets, not claims)
- Real recordings from at least one rubble-like setup are analysed, and the held-out result is reported **whatever it is**.
- Proposed targets to confirm in Q3: median 3-D error within 1.0 m at 2-5 m depth, 90% region containing the truth in at least 80% of held-out cases, no false candidate on the site's generator and vehicle decoys in the held-out set. If missed, the report says so and lists the likely causes.

## 7. Out of scope
Changing the structural-assessment part; live deployment; P2P sync; certifying anything for life-safety use.

## 8. Tests and quality gates
`tests/test_eval_real.py` (the scorer on a tiny synthetic "real-format" fixture with known truth: exact expected error, refusal below minimum n, interval values checked against a reference calculation); converter tests on hand-made tiny files including malformed ones; the held-out set is never read by any training or tuning script (a test greps for its path). Independent security review (untrusted dataset files), QA review, docs (`EVALUATION.md` real-data section, `CODEBASE_GUIDE.md`, `TEST_REPORT.md`), `/handoff`.

## 9. Questions for the developers (defaults used if unanswered)
- Q1: Which hardware can you use (geophones, contact mics, phones), and what setting (soil, rubble pile, slab)? Default: 6 channels into one audio interface, soil plus a small rubble pile.
- Q2: Minimum number of held-out recordings? Default: 30 source positions x 3 taps, plus 30 decoy recordings.
- Q3: The accuracy targets in section 6.
- Q4: May I download the public datasets in section 2 after you review their licences? Default: no downloads until you say yes.

## Change log
- 2026-12-18: draft written. Not approved. Implementation starts only after the developer types `APPROVE ITERATION_006`.
