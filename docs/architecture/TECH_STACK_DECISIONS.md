# Technology Stack Decisions

Status: **Proposed default, reviewable.** Decided 2026-12-18 with no prior code. Recorded in `docs/development/DECISIONS.md` as D-001. Changing it is cheap now and expensive after the first slice.

## Module workload analysis

| Module | Dominant workload | Needs |
|---|---|---|
| Signal conditioning (bandpass, wavelet denoise) | Vectorised array math on multi-channel waveforms | FFT, filters, wavelets |
| TDOA / GCC-PHAT localization | FFT cross-correlation, nonlinear least squares in 3D | FFT, optimisation, noise-robust numerics |
| Decoy rejection | Spectral and temporal feature tests | Statistics, spectral tools |
| Rubble 3D reconstruction and geometry | Point clouds / meshes, block segmentation | Mesh and geometry libraries |
| Defect detection (cracks, spalling, rebar) | Image / texture analysis | Image processing; ML only if justified |
| Structural stability, FoS, keystones | Rigid-body contact and/or FEM, repeated removal runs | Physics solver, linear algebra, sparse solvers |
| Routes, cavities, shoring | Graph search in 3D voxel space | A\*/RRT\* over grids |
| 3D command interface | Interactive rendering, LAN access from tablets | WebGL, WebSocket |

Real-time budget is soft: signals are short windows, simulations are batch jobs with progress reporting. Nothing here needs hand-written native code to meet a hackathon demo.

## Decision

| Layer | Choice | Responsibilities |
|---|---|---|
| Core + backend | **Python 3.13** | All signal processing, localization, structural simulation, geometry, planning, and the HTTP/WebSocket API |
| Scientific libs | NumPy, SciPy (FFT, signal, optimize, sparse), PyWavelets, trimesh/Open3D-class geometry (final pick in the geometry slice) | Algorithms |
| API | FastAPI + Uvicorn, pydantic models | Typed data contracts, input validation, WebSocket progress streams |
| Frontend | **TypeScript + Three.js**, built with Vite | 3D rescue command interface; static bundle served by the backend |
| Tests | pytest (+ hypothesis for properties), Vitest, Playwright for end-to-end | See `docs/quality/TEST_STRATEGY.md` |
| Python tooling | uv (env + lockfile), ruff, mypy | Format, lint, types |

Two languages, not three. The browser forces JavaScript/TypeScript for the interface; Python covers everything else.

## Alternatives evaluated

| Option | Verdict | Reason |
|---|---|---|
| Python only (PyVista/Qt GUI) | Rejected as default | Single language, but no LAN/tablet access and weaker interactive 3D than WebGL |
| TypeScript everywhere | Rejected | Scientific ecosystem (SciPy, wavelets, solvers) far weaker; we would reimplement GCC-PHAT, optimisation, FEM |
| C++ core | Rejected | Fastest, but build and packaging cost, slower iteration, harder for two students to explain and debug in a hackathon |
| Rust core | Rejected | Not installed, steeper learning curve, immature scientific ecosystem for our needs |
| Python + Rust/C++ hot spots | Deferred | Only if profiling proves a bottleneck; documented escape hatch, not a starting point |
| Plain JS (no TS) frontend | Rejected | Shared data contracts with the backend benefit from types; cost of TS is small |

## Disadvantages and limitations

- Python is slow for tight loops; mitigated by vectorisation and profiling before optimising.
- **Physics engine is unresolved.** Candidates: a custom NumPy/SciPy rigid-block + FEM solver (full control, easiest to explain and defend, more work) versus PyBullet or similar (faster to start, black-box, wheel/build risk on Python 3.13 that has not been tested). Required: a spike in the structural slice, with the choice recorded as a new decision. Judges asking for "physics-backed" results favour a solver we can explain.
- Two toolchains (Python, Node) to keep offline-installable.
- ML-based defect detection would add heavy dependencies; classical image analysis is preferred first.

## Offline compatibility

- Runtime has no network calls; the frontend bundle vendors Three.js and fonts (no CDN).
- Dependencies are pinned by lockfiles (`uv.lock`, `package-lock.json`) and installed from a prefetched wheel/npm cache for air-gapped machines. A tested offline-install procedure is a backlog item, not yet done.
- A CI-style test starts the app with networking blocked (planned in the test strategy).

## Integration strategy

Backend exposes a versioned REST + WebSocket API. Request/response models are defined once as pydantic schemas; TypeScript types are generated from the exported JSON Schema so contracts cannot drift. Algorithm modules are pure Python packages with no web imports, so they are testable without the server.
