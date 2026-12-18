# Architecture

Status: **Target architecture. No module is implemented yet.** Each module is marked as such until a completed iteration says otherwise. See `TECH_STACK_DECISIONS.md` for the stack and `docs/development/Project_Status.md` for progress.

SUB-SURFACE is a decision-support prototype. Outputs from simulation are engineering estimates, never certified structural safety assessments.

## Principles

1. Offline and air-gapped: no cloud calls, no CDN assets, no telemetry.
2. Algorithm packages are pure and independent of the web layer.
3. Results are computed, never hardcoded. Every number shown can be traced to an input and a test.
4. Uncertainty is first-class: localization returns an error region, structural results return assumptions.
5. Each feature is a complete vertical slice (input → processing → API → UI → tests).

## Module map

```
 sensors / files            Python backend                       Browser (LAN)
┌───────────────┐   ┌──────────────────────────────────┐   ┌───────────────────┐
│ waveforms     │──►│ ingest ──► validation            │   │                   │
│ (multi-ch)    │   │   │                              │   │  3D command UI    │
└───────────────┘   │   ▼                              │   │  (Three.js)       │
┌───────────────┐   │ signal ─► localization ─► decoy  │◄─►│  - victim markers │
│ 3D scan /     │──►│   (filters)  (GCC-PHAT,   filter │ WS│  - RED/GREEN      │
│ point cloud   │   │              TDOA, 3D)           │ + │    blocks         │
└───────────────┘   │                                  │REST  - routes/shoring│
┌───────────────┐   │ geometry ─► defects ─► structural│   │  - FoS readouts   │
│ images        │──►│ (rubble     (cracks,   (rigid body│   │                   │
└───────────────┘   │  blocks)     rebar)     /FEM, FoS,│   └───────────────────┘
                    │                         keystones)│
                    │ planning (routes, cavities, shoring)
                    │ api (FastAPI, pydantic contracts, job runner)
                    └──────────────────────────────────┘
```

## Modules and responsibilities

| Module (planned path) | Responsibility | Depends on |
|---|---|---|
| `src/ingest` | Parse and validate waveform, scan and image files; reject corrupt input | none |
| `src/signal` | Bandpass, denoising, SNR estimation | ingest types |
| `src/localization` | GCC-PHAT delay estimation, 3D TDOA solve, uncertainty, decoy rejection | signal |
| `src/geometry` | Rubble reconstruction, block segmentation, cavity and entry detection | ingest |
| `src/defects` | Crack, spalling, exposed-rebar detection | geometry, ingest |
| `src/structural` | Stability simulation, keystone removal test (>5 cm displacement), FoS, shoring check (FoS ≥ 2.0 under 200 kg load) | geometry, defects |
| `src/planning` | Safe extraction routes, shoring placement | geometry, structural |
| `src/api` | REST + WebSocket, job management, schema export | all of the above |
| `frontend/` | 3D interface, TypeScript types generated from API schema | api |
| `tests/`, `frontend/tests/` | Unit, integration, end-to-end, validation | all |

Paths are intentions; folders are created only when their first slice is implemented.

## Data flow (victim localization example)

1. User loads a multi-channel waveform file in the UI.
2. API validates format, channel count, sample rate, sensor geometry.
3. `signal` conditions each channel; `localization` estimates pairwise delays and solves 3D position with an uncertainty region; the decoy filter classifies the source.
4. API streams progress over WebSocket and returns a typed result.
5. UI renders the estimated position, uncertainty and decoy verdict.

## Trust boundaries

Local files and API input are untrusted. Details and mitigations: `docs/quality/THREAT_MODEL.md`.

## Open architectural questions

- Physics engine choice (custom solver vs. library) — resolve by a spike in the structural slice.
- Peer-to-peer sync between devices — scope not defined in the requirements given; do not build until clarified.
- Geometry library selection.
