# SUB-SURFACE

**Zero-connectivity under-debris life localization and structural bearing-capacity OS.**
HackKumbh 2026, YCCE Nagpur · SDG-03 · repo `galaxy-hivemind/YcceHackKumbh26_WeCanDoIt`

An offline rescue **decision-support** prototype for the first minutes after a building collapse. It does two jobs on one laptop with no network:

- **Part A: where is the victim?** From a multi-sensor recording of a knock (simulated here, or a file you upload) the program locates the source in 3-D (position, depth, uncertainty). It is built not to report a survivor candidate when it only hears a generator (zero false alarms on our own generator decoy), but it does not reject all clutter; see section 7.
- **Part B: how do we get in without bringing it down?** From a scene of the rubble it ranks which pieces are keystones (removal makes more of the pile fall), finds routes through the voids to the victim and ranks them by estimated risk and estimated time, and checks a beam's Factor of Safety after propping. A photo reader turns a picture of a surface into suggested damage entries and draws the evidence on the photo. A Commander screen puts it all on one page.

> **Read this first.** Everything is a prototype validated on **simulated or entered data**. Nothing here is a certified safety assessment or an engineering approval. A route is "lower risk" compared with the others, never "safe". A candidate victim is never "confirmed". Targets (2 to 8 m depth, -5 to -10 dB SNR, zero false alarms on the generator decoy, keystone removal over 5 cm, Factor of Safety at least 2.0 after shoring under 200 kg) are targets until [`EVAL_REPORT.md`](EVAL_REPORT.md) measures them, and that report lists what was **not** measured.

**Quick look without installing anything:** open [`docs/interactive-readme.html`](docs/interactive-readme.html) in any browser (one self-contained offline page).

## Contents
1. [What is implemented](#1-what-is-implemented)
2. [100% air-gapped: what it means and how to check it](#2-100-air-gapped-what-it-means-and-how-to-check-it)
3. [Install and run](#3-install-and-run)
4. [How to use it](#4-how-to-use-it)
5. [Inputs and file formats](#5-inputs-and-file-formats)
6. [How it works](#6-how-it-works)
7. [Measured results](#7-measured-results)
8. [API](#8-api)
9. [Repository layout](#9-repository-layout)
10. [Data, models and licences](#10-data-models-and-licences)
11. [Tests and quality gates](#11-tests-and-quality-gates)
12. [Limitations](#12-limitations)
13. [Team workflow and documents](#13-team-workflow-and-documents)
14. [Troubleshooting](#14-troubleshooting)

---

## 1. What is implemented

| Area | What you get | Where |
|---|---|---|
| **Part A localization** | 8-sensor synthetic geometry; zero-phase band-pass; GCC-PHAT pairwise delays; consistency check that drops a bad sensor pair; TDOA solve (grid search + Gauss-Newton); 90% uncertainty region; warning when a flat array makes depth ambiguous | `src/subsurface/localization/`, `signal/` |
| **Part A knock vs clutter** | NumPy logistic-regression knock detector on beamformed features; three operating points (`strict`, `sensitive`/balanced, `recall`); the empty-rubble generator decoy returns `NO_CANDIDATE` | `src/subsurface/detection/` |
| **Part A inputs** | Built-in scenarios (real ESC-50 knock, synthetic taps, generator decoy, clutter decoy, noise only, classic demo) and upload of your own multi-channel `.npz` recording | `src/subsurface/api/app.py` |
| **Part B scene and feature sheet** | Rubble as rigid blocks (generated cases or your own scene `.json`); a feature sheet where every value records who entered it (person or AI), confidence, undo, export and import; an AI value can never overwrite a person's | `src/subsurface/structure/` |
| **Part B keystones** | Static rigid-block equilibrium (linear programme, friction cone, no tension). Each element is removed in turn under many friction and damage assumptions; red = keystone, amber and green for the rest (each colour comes with a word and its share of runs); "show what happens" before touching anything | `src/subsurface/structure/` |
| **Part B cavity, entry routes, safe-route ranking** | 10 cm voxel map of the void; hand-written A* from the victim to every open entry; up to K distinct routes. Each route has an **estimated risk** (0 to 1) and an **estimated time** (minutes, with a model range). The program labels the lowest-risk and the fastest route and marks routes that no other route beats on both. Chart, table and one-sentence trade-off on the Commander screen | `structure/routes.py` |
| **Part B shoring and Factor of Safety** | OpenSeesPy beam model, staged props, 200 kg rescuer at the worst position, aftershock load, the governing check is reported (for example bending or shear); target 2.0 | `structure/shoring.py` |
| **Photo reader** | A small CNN (NumPy inference) reads 32 x 32 tiles of a photo and **suggests** spalling, exposed rebar or corrosion with the measured precision as its confidence; draws the tiles that led to each suggestion on the picture; never fills cracks or material | `src/subsurface/perception/`, `frontend/src/overlay.ts` |
| **Commander screen** | One page: scene, removal order, routes with risk and time, victim, Factor of Safety, limitations. A preliminary answer in seconds, refined with more runs, labelled PRELIMINARY or REFINED | `frontend/src/commander.ts` |
| **Offline by construction** | Binds `127.0.0.1` only, no CORS, Host-header allow-list, no CDN, every asset bundled | `api/app.py`, `frontend/` |
| **Evidence** | Generated `EVAL_REPORT.md`, route report, perception and overlay measurements, threat model, security audit, test report | `docs/quality/` |

Implemented iterations (details in [`docs/development/Project_Status.md`](docs/development/Project_Status.md) and [`docs/prompts/`](docs/prompts)). Each feature was built as a numbered iteration with its own approved prompt. The newest, ITERATION_015 (route risk and time ranking), was security-reviewed, but its final full test run and QA pass were **not** completed before it was pushed; see [`docs/quality/TEST_REPORT.md`](docs/quality/TEST_REPORT.md).

---

## 2. 100% air-gapped: what it means and how to check it

**Design rule:** after the one-time install, the program needs no network, ever. There is no account, no cloud service, no CDN, no telemetry, no map tiles, no online font, no model download.

What enforces it:
- The server binds **`127.0.0.1:8765` only** and accepts only the Host values `127.0.0.1:8765` and `localhost:8765` (blocks DNS-rebinding). No CORS. Same-origin check on state-changing calls.
- The web UI is a Vite build in `frontend/dist`; **Three.js and all code are bundled**. The page's security policy allows only the same origin. The header reads "Local only · no network resources".
- Models are small `.npz` files read without pickle; inference is plain NumPy (the heavy training libraries are not runtime dependencies).
- A photo you choose is handled by the **local** server on the same machine; nothing is uploaded anywhere else.

What was **verified**:
- The Playwright tests block non-loopback requests and count them (expected: zero); the Python tests block non-loopback sockets. See [`docs/quality/TEST_REPORT.md`](docs/quality/TEST_REPORT.md).
- Earlier iterations (Part A) were also run under a macOS outbound-deny sandbox profile (see [`EVALUATION.md`](EVALUATION.md)); this was **not** repeated for the newest iteration (015).
- Every asset (code, Three.js, styles) is bundled into `frontend/dist`; nothing is loaded from a CDN.

What was **not** verified: running on a second, physically disconnected machine, and Windows or Linux. "Network switched off" was tested with the sandbox profile, not by pulling the cable. Do your own check before the demo:

```bash
# macOS: run the server with all outbound network denied (loopback allowed), then open the page
cat > /tmp/nonet.sb <<'EOF'
(version 1)
(allow default)
(deny network-outbound)
(allow network-outbound (remote ip "localhost:*"))
(allow network-outbound (remote unix-socket))
EOF
sandbox-exec -f /tmp/nonet.sb uv run python -m subsurface.api.app
```

Or simply switch Wi-Fi and Ethernet off and follow [section 4](#4-how-to-use-it). In the browser, open developer tools > Network: every request must go to `127.0.0.1`.

**Preparing an air-gapped laptop.** The network is needed only for the one-time install (and only if you retrain models):

| Needs network once | Command |
|---|---|
| Python packages | `uv sync --extra physics` |
| Frontend packages | `npm --prefix frontend install` |
| (tests only) browser for Playwright | `(cd frontend && npx playwright install chromium)` |
| (retraining only) ESC-50 audio, CODEBRIM photos, `torch`, `pillow` | see [section 10](#10-data-models-and-licences) |

Do these on a connected machine, build the UI (`npm --prefix frontend run build`), make sure `models/*.npz` exist (section 10), then copy the **whole folder**, including `.venv`, `frontend/node_modules`, `frontend/dist` and `models/`, to the air-gapped machine. A virtual environment is tied to its absolute path and to the Python it was built with, so use the same OS, CPU type and folder path, or repeat the install there from a copied package cache. **Not tested here:** moving the folder to another machine. The safest route for a demo is to install on the demo laptop itself while online, then go offline.

---

## 3. Install and run

Requirements: Python 3.12 or newer (developed on 3.13), [`uv`](https://docs.astral.sh/uv/), Node.js with npm (a current LTS release). Tested on macOS (Apple silicon).

```bash
git clone https://github.com/galaxy-hivemind/YcceHackKumbh26_WeCanDoIt.git
cd YcceHackKumbh26_WeCanDoIt

uv sync --extra physics                 # Python dependencies; "physics" adds OpenSeesPy for the Factor of Safety
npm --prefix frontend install           # frontend dependencies
npm --prefix frontend run build         # builds frontend/dist (the server serves it)

uv run python -m subsurface.api.app     # http://127.0.0.1:8765  (loopback only)
```

Open **http://127.0.0.1:8765** (or `http://localhost:8765`; any other host name is refused on purpose).

**What works from a plain clone.** Models and datasets are git-ignored (licences, section 10), so a fresh clone has no `models/*.npz`:

| Feature | Needs |
|---|---|
| Part A localization of synthetic scenarios and of your own recordings, map and 3-D view | nothing else |
| Knock detector, clutter and decoy rejection, and the real ESC-50 knock and clutter scenarios | ESC-50 audio, then `build_clip_bank.py` and `train_detector.py` (section 10) |
| Structure tab: scene, keystones, what-if, routes with risk and time, Commander screen | nothing else |
| Factor of Safety after shoring | the `physics` extra (OpenSeesPy) |
| Photo reader and overlay | `models/perception_v1.npz` (train it, section 10); without it the reader says the model is missing and everything else still works |

Not tried: running a bare clone end to end. The results in section 7 were measured with all of these files in place.

Run the tests: [section 11](#11-tests-and-quality-gates).

---

## 4. How to use it

The page has four tabs. A three-minute walk-through is in [`docs/development/DEMO_SCRIPT.md`](docs/development/DEMO_SCRIPT.md).

### Map + depth and 3D view (Part A)
1. Choose a **scenario** in the left panel. `Buried knock` places a knock 2 to 8 m down; `Empty rubble + generator (decoy)` must give **no candidate**.
2. Choose the **operating point**: `strict` (fewest false alarms, misses weak knocks), `sensitive`, or `recall` (default, most permissive). Set SNR and seed (the scenario is reproducible).
3. Press **Generate & analyse**. The banner states the answer in words. The map shows the sensors, the estimated spot and the 90% uncertainty region; the side view shows depth with its uncertainty. The 3-D tab shows the sensors, the estimate and a probability cloud.
4. Or **upload your own recording** (`.npz`, format in section 5).
The result is a candidate for a rescuer to check, never a confirmed survivor. A flat sensor array warns that depth is ambiguous.

### Structure tab (Part B)
1. **Create a scene**: pick a generated case (arch with keystone, lintel on two columns, lean-to slab, pancake stack, staged cavity) and a seed, **or** load your own scene `.json`.
2. **Feature sheet**: edit the recorded surface features (for example material, cracks, spalling, exposed rebar, corrosion). Each value shows its source (person or AI) and confidence; undo, export and import are available. AI values are suggestions and can never overwrite yours.
3. **Photo reader** (optional): choose a photo of a surface and press **Read photo**. Shaded tiles on the picture show where each suggestion comes from; the legend gives the measured precision. "Unshaded" does **not** mean undamaged.
4. **Analyse**: keystone map with red, amber, green outlines plus words and a table, each with its share of runs. **Show what happens** simulates removing one element first.
5. **Find routes**: ranked entry routes on the plan view.
6. **Suggest props / Factor of Safety**: pick the roof slab or a beam.

### Commander tab
Press **Run commander view**. In seconds you get a PRELIMINARY screen, then it refines to REFINED (200 runs). It shows the scene, removal order, victim position (given by the scene, not measured), the routes, the Factor of Safety and the limitations list.

**Reading the routes.** Each route row shows:
- an **estimated risk** (0 to 1, lower is better) from three terms: keystone exposure, clearance and retreat (the combined score's terms without length);
- an **estimated time** to the victim zone, with a model range, from assumed speeds (upright 0.6, crawl 0.3, squeeze 0.1 m/s, plus a 30 s entry allowance, rounded to 0.5 min);
- badges in words for the lowest-risk route, the fastest route, and any route that no other route beats on both risk and time;
- a risk-versus-time chart with the same numbers in a table, and a one-sentence summary of the trade-off.

"Safest" (the label in the data) only means lowest estimated risk among the routes found. The speeds are our assumptions, not measured. On the built-in staged cavity every route is short and upright, so the routes tie on estimated time (0.5 min); the trade-off is shown by a constructed two-passage scene in the tests and in [`docs/quality/ROUTE_TRADEOFF_REPORT.md`](docs/quality/ROUTE_TRADEOFF_REPORT.md).

---

## 5. Inputs and file formats

**Recording (`.npz`, Part A upload).** Exactly these members (anything else is refused): `data` (channels x samples, float), `fs` (scalar sample rate, Hz), `sensor_positions` (channels x 3, metres), `meta_json` (a JSON string with `schema: "recording.v1"`, `units`, `sensors` list of `{id, type}`, `meta`). At least 4 usable channels are needed. Size and shape limits are enforced before anything is loaded.

**Scene (`.json`).** A scene described in metres. Schema, units and errors: [`docs/architecture/STRUCTURE_SCHEMA.md`](docs/architecture/STRUCTURE_SCHEMA.md) (also `GET /api/structure/schema`).

**Feature sheet export and import (`.json`).** The edit log and values round-trip through the Structure tab.

**Photo.** PNG, JPEG or WebP. Photos that fail the quality gate (blurred or low light) get no suggestions and a reason.

**Safe handling.** All files and API input are treated as untrusted and validated at the boundary (typed errors, no input echoed, size limits, no pickle).

---

## 6. How it works

**Localization (Part A).** For each sensor pair, GCC-PHAT (cross-correlation of phase only) gives the arrival-time difference and a peak-to-sidelobe ratio. A triangle-closure test removes a pair that contradicts the rest. The remaining delays constrain the source to hyperboloids; a TDOA solver (grid search then Gauss-Newton) finds position and depth with an assumed wave speed of 3000 m/s and its uncertainty. A beamformed-feature logistic regression decides knock versus clutter, with thresholds set per beam-strength bin on held-out audio. Result states: `DETECTED`, `NO_DETECTION`, `NO_CANDIDATE`, `INSUFFICIENT_DATA`, `INVALID_INPUT`.

**Keystones.** Each element is a rigid block resting on others by friction only. For a given friction, a linear programme asks whether contact forces that push but never pull, inside the friction cone, can balance every block. Removing each element in turn under many friction and damage assumptions gives, per element, the share of runs in which its removal is flagged as destabilising; that share sets its colour (red, amber or green). The 5 cm displacement target is a target, not a measured result (see [`EVAL_REPORT.md`](EVAL_REPORT.md)).

**Routes, risk and time.** The void is a voxel grid. A cell is walkable only if a rescuer-sized gap exists (the minimum width and height are assumptions, not from a rescue protocol). A* runs from the victim zone to every open entry; extra cost near likely keystones steers it away. Per route:
- *combined score* (the original ranking): a weighted sum of exposure, clearance, length and retreat terms;
- *risk*: the same terms without length, renormalised;
- *time*: sum over steps of length divided by the assumed speed for that step's regime, plus the entry allowance.
The server compares the reported values only (risk to 2 decimals, time to 0.5 min), so two routes that show the same number never rank differently.

**Factor of Safety.** An OpenSeesPy beam model of a 1 m strip with a 200 kg rescuer at the worst position, 10% lateral aftershock, and props suggested to reach the target 2.0. Strengths, prop capacity and loads are unreviewed developer assumptions.

**Photo reader.** A small CNN on 32 x 32 tiles, trained on simulated patches plus CODEBRIM concrete-bridge photos, with probabilities calibrated by temperature scaling. A defect is suggested only if at least K tiles reach 0.70 (spalling 5, rebar 5, corrosion 1); the confidence shown is the **measured** photo-level precision of that rule on held-out photos, not the raw model score.

Deeper explanations written for judges: [`docs/learning/CODEBASE_GUIDE.md`](docs/learning/CODEBASE_GUIDE.md), [`docs/architecture/STABILITY_ENGINE.md`](docs/architecture/STABILITY_ENGINE.md), [`docs/architecture/ARCHITECTURE.md`](docs/architecture/ARCHITECTURE.md).

---

## 7. Measured results

All from **simulated** data unless stated. Full tables, intervals, source-file checksums and the list of what was not measured: [`EVAL_REPORT.md`](EVAL_REPORT.md) (generated from recorded results; do not edit by hand).

| Claim | Measured | Status |
|---|---|---|
| Localization at -5 dB white noise (100 held-out cases) | median error 0.19 m, p90 0.38 m, detection 100% | simulated |
| Localization at -10 dB white noise | median 0.53 m, p90 1.42 m, max 2.16 m, detection 97% | simulated |
| Zero false alarms on the generator decoy | 0 of 150 (95% upper bound 2.4%), 0 of 100 noise-only, in every mode | met on **our own** decoy; the organizers' blind decoy was not seen |
| Other coherent clutter (engines, saws, rain) | strict 3.0%, sensitive 4.0%, **recall 33.5%** false alarms | **not zero**; default mode lets about a third through |
| Keystone detection vs designed truth | precision 1.0, recall 1.0 over 25 scenes | best case: generator and solver share assumptions |
| Factor of Safety after shoring | reaches 2.0 on constructed light timber and steel beams after props; generated concrete elements are above 2.0 without props | beam only, unreviewed assumptions |
| Photo reader on held-out bridge photos (149 photos) | precision spalling 0.76, rebar 0.80, corrosion 0.78 (95% intervals about 0.65 to 0.89); cracks: no useful detection | not validated on collapsed buildings |
| Route risk and time (56 scenes) | seven invariants held on all 51 scenes with routes; safest differs from fastest in 6 of 26 constructed scenes and 0 of 25 generator scenes | speeds are assumptions |
| Higher recall than the plain localizer baseline | equal, not higher | **not met** |
| Real-world validation | none | **not established** |

Run time on the staged cavity: keystone analysis about 0.6 s.

---

## 8. API

Local only, `http://127.0.0.1:8765`. Errors are returned as `{code, message}`; an unknown id is a 404.

| Method and path | Purpose |
|---|---|
| `GET /api/health` | liveness |
| `POST /api/synth` | generate a scenario or synthetic recording |
| `POST /api/recordings` | upload a `.npz` recording |
| `GET /api/recordings/{id}/channel/{k}` | waveform and spectrum of one channel (decimated) |
| `POST /api/localize` | localization only |
| `POST /api/analyze` | localization plus knock detector, `mode` strict, sensitive or recall |
| `GET /api/results/{id}` | a stored result |
| `GET /api/structure/cases` · `limitations` · `schema` | generated cases, the limitations list, the scene schema |
| `POST /api/structure/scene` | create a scene (a generated case with a seed, or your own scene JSON) |
| `GET /api/structure/{id}` | scene and sheet |
| `POST /api/structure/{id}/sheet/undo` · `GET .../sheet/export` · `POST .../sheet/import` | feature sheet |
| `POST /api/structure/{id}/perceive` | photo to suggestions and overlay |
| `POST /api/structure/{id}/analyze` | keystone map and removal ranking |
| `POST /api/structure/{id}/whatif` | remove one element, see what moves |
| `POST /api/structure/{id}/routes` | routes with risk, time, labels and trade-off (`speeds_m_s` optional, for sensitivity runs) |
| `POST /api/structure/{id}/shore` | props and Factor of Safety |

---

## 9. Repository layout

```
src/subsurface/
  localization/  signal/       Part A: GCC-PHAT, TDOA, consistency, synthetic generator
  detection/                   knock detector (NumPy), features, dataset
  structure/                   scene, feature sheet, equilibrium, removal, routes, shoring, generator, constructed scenes
  perception/                  photo model (NumPy inference), calibration, quality gate
  api/                         FastAPI app and structure router
  limitations.py  evalreport.py  errors.py
frontend/                      TypeScript + Three.js (Vite): src/, tests/ (Vitest), e2e/ (Playwright)
tests/                         pytest suites and fixtures
scripts/                       training, evaluation, report and fixture generators
docs/                          architecture, development, quality, learning, collaboration, prompts
models/  data/                 git-ignored model weights and datasets (not in the repository)
EVAL_REPORT.md  EVALUATION.md  PRD.md  CLAUDE.md
```

---

## 10. Data, models and licences

Not in the repository (licences and size): ESC-50 audio (CC BY-NC), CODEBRIM bridge photos (non-commercial), and the trained weights `models/*.npz`. They are git-ignored; do not commit them. Everything below runs offline once the files are on disk.

```bash
# knock detector (ESC-50 unpacked in data/raw/esc50/x)
uv run python scripts/build_clip_bank.py
uv run python scripts/train_detector.py

# photo model (CODEBRIM on disk; needs: uv sync --extra vision, training only)
uv run python scripts/extract_codebrim.py
uv run python scripts/train_perception.py
```

Held-out evaluations write their result once (`scripts/eval_detection.py`, for example, refuses to overwrite its file). Regenerate the reports with `uv run python scripts/make_eval_report.py` and `uv run python scripts/make_interactive_readme.py`.

Licence: no open-source licence file has been chosen yet. Third-party data keeps its own licence.

---

## 11. Tests and quality gates

```bash
uv run pytest                              # Python (unit, API, regression, validation)
uv run ruff check .                        # lint
npm --prefix frontend run typecheck        # TypeScript
npm --prefix frontend test                 # Vitest
(cd frontend && npx playwright install chromium)    # once, needs network
npm --prefix frontend run build && npm --prefix frontend run e2e   # Playwright; port 8765 must be free
./scripts/check.sh                         # everything that is available
```

A feature counts as complete only when its acceptance criteria are met, tests and lint pass, an independent security review and a QA pass are done, docs are updated, and offline operation is verified. Tests assert known ground truth (hand-computed answers, closed forms, golden files), not just "not null". Current honest status per iteration, including what was **not** run, is in [`docs/quality/TEST_REPORT.md`](docs/quality/TEST_REPORT.md); security findings in [`docs/quality/SECURITY_AUDIT.md`](docs/quality/SECURITY_AUDIT.md); open bugs in [`docs/quality/BUG_TRACKER.md`](docs/quality/BUG_TRACKER.md).

---

## 12. Limitations

- **Simulated data only.** No real collapse, real through-rubble recording or real site was used. The generator and the analysis share simplifications, so agreement is a best case.
- **Hidden damage cannot be seen.** The feature sheet covers surface features only.
- **Photo model is weak on real photos**: right about 3 times in 4 when it reports spalling, rebar or corrosion, misses most defects, detects no cracks, and is not validated on collapsed buildings, brick, steel or timber. A missed defect is not evidence of none. Material is never filled from a photo.
- **Rigid blocks, static analysis.** No cohesion, tension or dynamics; real rubble shifts after the first removal.
- **Beam only.** The Factor of Safety does not check walls, connections or the ground. Strengths, damage factors, prop capacity and loads are unreviewed assumptions.
- **Routes use assumed clearances and assumed speeds.** The search returns a limited number of routes, so a route with less risk or less time may exist that was not found. Times exclude digging, shoring and extraction.
- **Localization.** Straight rays and one wave speed; the default `recall` mode lets about a third of coherent clutter through; the 90% region is not a guarantee (66% coverage at -10 dB white noise).
- **Not seen or not run:** the organizers' blind decoy and blind files, pilot readability, a physically disconnected second machine.

The full list is in [`EVAL_REPORT.md`](EVAL_REPORT.md) sections 7 and 8 and in the Commander screen's limitations box.

---

## 13. Team workflow and documents

Two student developers, each with their own Claude Code; GitHub is the shared memory. Rules for every session: [`CLAUDE.md`](CLAUDE.md). A feature is never implemented from a described idea: `/feature <idea>` writes a draft in `docs/prompts/drafts/`, the developer edits it, and only the exact message `APPROVE ITERATION_NNN` starts implementation. Branches `type/short-name`, Conventional Commits, nothing merged or pushed over someone else's work without approval ([`docs/collaboration/GIT_WORKFLOW.md`](docs/collaboration/GIT_WORKFLOW.md)).

| Document | What it is |
|---|---|
| [`docs/interactive-readme.html`](docs/interactive-readme.html) | offline interactive overview |
| [`EVAL_REPORT.md`](EVAL_REPORT.md) · [`EVALUATION.md`](EVALUATION.md) | measured results and limits |
| [`docs/development/DEMO_SCRIPT.md`](docs/development/DEMO_SCRIPT.md) | three-minute demo |
| [`docs/development/Project_Status.md`](docs/development/Project_Status.md) · [`DECISIONS.md`](docs/development/DECISIONS.md) | status and every design decision |
| [`docs/learning/CODEBASE_GUIDE.md`](docs/learning/CODEBASE_GUIDE.md) | how the code works, with judge questions |
| [`docs/architecture/`](docs/architecture) | architecture, stability engine, schema, stack |
| [`docs/quality/`](docs/quality) | test report, security audit, threat model, validation |
| [`PRD.md`](PRD.md) | requirements |

---

## 14. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `Address already in use` on 8765 | another copy is running; stop it (the port is fixed so the Host allow-list can be exact) |
| 403 `FORBIDDEN_HOST` | open `http://127.0.0.1:8765` or `http://localhost:8765`, not a LAN name or IP |
| Blank page or old behaviour | rebuild the UI: `npm --prefix frontend run build`, then hard-reload |
| "perception model file is missing" | `models/perception_v1.npz` is not in a fresh clone; train it (section 10). The rest works |
| Real-knock scenarios unavailable | the ESC-50 clip bank is not built (section 10) |
| Factor of Safety does not run | it needs OpenSeesPy: `uv sync --extra physics` |
| Photo gives no suggestions | the quality gate refused it (blurred or low-light photos), or no defect rule fired; a reason is shown for refusals |
| Playwright cannot start the server | free port 8765 first; the tests start their own server |
