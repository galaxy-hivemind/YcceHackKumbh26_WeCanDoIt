---
iteration: 005
title: Attach an audio recording (multichannel WAV) with an in-browser sensor setup
status: DRAFT
created: 2026-12-18
author: unconfirmed
prd: FR-DATA (real-recording intake), FR-UI-002 (partial)
depends_on: ITERATION_004 (display), ITERATION_002 (detector)
---

# ITERATION_005 - Let a user attach a real audio recording and get an answer from it (Part A only)

## 1. Problem
The only file the site accepts is our own `.npz` "recording.v1". A rescuer, a judge, or a developer with a recorder has a **WAV file**, not an NPZ. Nothing real can be tried today without writing Python first.

## 2. What is and is not possible (read before approving)
- **Position needs several channels.** Localization uses arrival-time differences between sensors, so it needs **at least 4 synchronised channels** (existing rule `MIN_CHANNELS = 4`) **and the coordinates of every sensor**. A single audio file from one microphone cannot give a position. This is physics, not a missing feature.
- **One multichannel WAV** (written by one multichannel recorder or audio interface, so all channels share one clock) is supported. **Several separate phones or recorders are not**: their clocks drift and start at different times, which breaks the delays. The UI must say so.
- **A mono or stereo file** is accepted only for "listen only": waveform, spectrum, loud-event times. It gets verdict `INSUFFICIENT_DATA` with the reason "needs at least 4 channels with known positions". **No knock-vs-clutter verdict is given for mono**, because the detector was trained on array features and has not been evaluated on a single channel (see Q2).
- **Audio is not ground vibration.** A microphone recording is sound in air (about 343 m/s), not a wave in rubble (assumed 3000 m/s). The physics of arrival differences is the same, so the user must set the wave speed. Results outside our evaluated conditions already carry the "outside the evaluated conditions" caveat (domain gate); this iteration must make that caveat prominent for WAV input.

## 3. Functional requirements
FR-1 **Attach control** next to the existing `.npz` control: accepts `.wav` (PCM 16/24/32-bit and 32-bit float). No new Python package: use the standard `wave` module or `scipy.io.wavfile` (already installed). Other formats (mp3, m4a, flac) are rejected with a clear message "convert to WAV first"; none are decoded.
FR-2 **Sensor setup panel** shown after a WAV is chosen: one row per channel with x, y, z in metres (z <= 0 below ground, positive up) and an id; defaults on a regular layout that the user must confirm; optional paste or load of a small local CSV (`id,x,y,z`). A **wave speed** field with presets "rubble/soil (assumed 3000 m/s)" and "air (343 m/s)"; the fitted speed is still estimated by the solver within the usual prior.
FR-3 **Conversion** server-side to the internal `Recording`: float conversion, channel selection, optional trim to a user-chosen window (start, length). Because `MAX_SAMPLES = 300000`, long or high-rate files are **resampled to the analysis rate first** (reuse the existing resampler, flagged as resampled) or trimmed, whichever the user chooses, with a visible "used 10 s of 42 s" note. Never silently truncate.
FR-4 **Same analysis path** as the `.npz` upload (`/api/analyze`, clutter tests, domain gate). Ground truth is absent, so no test overlay is shown.
FR-5 **Honest UI.** A fixed notice for any attached file: "Real recording, not validated. Accuracy figures in EVALUATION.md come from simulated data." Mono/stereo shows listen-only (FR above). Unsynchronised multi-device recordings are explained in one sentence.
FR-6 **Limits and validation** (SEC): max file size (existing 32 MB), max channels 32, max frames after decoding computed from the **header before reading samples**, reject sample widths and formats not listed, reject sample rates outside 1 kHz to 192 kHz, reject non-finite/clipped-flat channels via the existing QC, positions finite and within +/-200 m, escape every file-derived string (channel names, file name).
FR-7 **Offline**: nothing is fetched; no codec downloads.
FR-8 **Docs**: `CODEBASE_GUIDE.md` section; a short "how to record and attach" note in the UI that names the 4-channel and one-clock requirement.

## 4. Out of scope
Decoding mp3/m4a/flac; combining separate devices; clock-drift or clock-offset estimation; live microphone capture in the browser; training a single-channel detector; changes to `localization/` or `detection/` logic (only a thin WAV reader and request fields are added).

## 5. Affected files (expected)
New `src/subsurface/localization/wav_io.py` (parse + validate, pure), `src/subsurface/api/app.py` (new `/api/upload_wav` taking the file plus a JSON setup, same caps and typed errors), `frontend/index.html`, `frontend/src/main.ts`, `frontend/src/api.ts`, new `frontend/src/setup.ts` (setup table logic, unit-testable), tests in `tests/` and `frontend/tests/`, `frontend/e2e/`.

## 6. Tests
- Round trip: write a multichannel WAV from a synthetic recording (16-bit and float), upload through the API, localize: the result must match the NPZ path within quantisation error (tolerance stated from the bit depth).
- Bad inputs: truncated header, 0 channels, 33 channels, huge declared frame count with a tiny body (decompression-bomb style), 8-bit/ADPCM/odd formats, NaN floats, wrong extension, sample rate 100 Hz and 500 kHz, positions with NaN, mono and stereo (listen-only verdict), 3 channels (below minimum).
- Long file: 60 s at 48 kHz is handled by the declared resample/trim path with a visible note; the reported times of events match the original file times.
- UI: setup table validation, CSV paste, banner wording for the new verdict, the real-recording notice is always present, nothing is sent until the user confirms the setup.
- Offline run under the network-deny sandbox.

## 7. Acceptance criteria
1. A 6- or 8-channel WAV generated from a synthetic recording gives the same candidate position as the NPZ route within the stated tolerance.
2. Every bad input above fails with a typed error and no crash; no unbounded memory (header-based limits tested).
3. Mono/stereo never produces a CANDIDATE or a position.
4. The UI states the 4-channel, one-clock and not-validated limits before analysis.
5. ruff, typecheck, build, all earlier tests pass; independent security and QA passes done; offline run done.

## 8. Questions for the developers (defaults used if unanswered)
- Q1: Which sensors will actually be used (geophones, contact microphones, phones)? Default: a single multichannel audio interface with 4-8 channels.
- Q2: Should mono get an advisory "knock-like events" detector? Default: no (listen only) until a single-channel model is evaluated separately.
- Q3: Default z for channels (surface = 0)? Default: 0, user-editable.
- Q4: Keep `.npz` as the format for sharing recordings between developers? Default: yes.

## Change log
- 2026-12-18: draft written. Not approved. Implementation starts only after the developer types `APPROVE ITERATION_005`.
