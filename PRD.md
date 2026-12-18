# PRD — Project SUB-SURFACE

**Zero-Connectivity Under-Debris Life Localization and Structural Bearing-Capacity OS**

## 1. Document Control and Version History

| Field | Value |
|---|---|
| Document | `PRD.md` (repository root) |
| Version | 0.2 (draft for team review) |
| Date | 2026-12-18 |
| Authority | HackKumbh 2026 Participant Handbook, SDG-03, pp. 38–40 (read directly from `hackkumbh-2026-participant-handbook.pdf`). Cited as **HB-p38/p39/p40**. |
| Status of this PRD | Specification only. **No requirement below has been implemented or verified.** Targets are acceptance criteria, not achieved results. |
| Owners | Developer A, Developer B (identities unconfirmed) |

### 1.1 Labelling convention (used throughout)

| Label | Meaning |
|---|---|
| **HB** | Stated in the handbook. Mandatory. Quoted or preserved with exact numbers. |
| **PROPOSED** | Our engineering recommendation. Not from the handbook; may be changed by team decision. |
| **TO VERIFY** | A fact, version, URL, licence or capability not in the handbook and not yet verified from an authoritative source. |
| **OPEN** | An ambiguity or missing input. Flagged, not silently resolved (see §24). |
| P0 / P1 / P2 | Priority. P0 = needed for the handbook's mandatory 24-hour MVP and hard gates. P1 = important improvement. P2 = future. |

### 1.2 Version history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-18 | First draft (`prd.md`, 108 lines), written from the team's problem summary without reading the handbook. |
| 0.2 | 2026-12-18 | Full rewrite from the handbook. Renamed to `PRD.md`. See §1.3. |

### 1.3 Audit of PRD v0.1 (gap analysis)

| Gap in v0.1 | Resolution in v0.2 |
|---|---|
| Not based on the handbook; thresholds paraphrased | Every threshold re-derived from HB-p38–40; register in §27.2 |
| Missed that P2P LAN squad sync (Yjs/Automerge) is **mandatory scope** and listed it as an "open question" | Module G, FR-OFF-*, §17 |
| Treated physics engine as undecided between a custom solver and a library | Handbook names OpenSeesPy / PyBullet / Rapier3D and the rubric says "Real computational mechanics"; §14.3, §24 |
| No RED/AMBER/GREEN definition; rubric explicitly says Red/Amber/Green | §15.5, FR-STR-011 |
| No datasets (ESC-50, UrbanSound8K, Landslide4Sense, RescueNet, CODEBRIM, ObsPy) | §14 |
| No exclusions, disqualifiers or hard gates | §7, §19 |
| No live-stage test, no 100-point rubric, no `EVAL_REPORT.md` | §19, §20 |
| No requirement IDs, acceptance criteria, data model, roles, risks, traceability | §9–12, §21, §26 |
| Sensor/rubble input formats, SNR definition, signal type not flagged as unknown | §24 |

---

## 2. Executive Summary

SUB-SURFACE is an **offline, air-gapped rescue decision-support platform**. It (A) localizes living beings trapped under collapsed structures from multi-channel elastic/acoustic waveforms using physics-based TDOA triangulation, rejecting empty-rubble generator decoys; (B) reconstructs a 3D rubble scene, finds voids and entry holes, degrades material strength from detected concrete defects, simulates structural stability to label **RED keystone** vs **GREEN safe** blocks, computes residual bearing capacity and a Factor of Safety (FoS), and routes extraction and shoring; and (C) presents everything in a 100%-offline tactical 3D UI with peer-to-peer LAN squad sync.

The handbook's pass/fail targets (HB-p38, p40): localize buried signals at **2–8 m** depth at **−5 to −10 dB SNR**; **0% false alarms** on generator decoys; label keystones where removal causes **> 5 cm** displacement; verify **FoS ≥ 2.0** after recommended shoring under a **200 kg** rescuer load; everything in **Airplane Mode**. Outputs are summarized in a mandatory `EVAL_REPORT.md` produced air-gapped.

It is a **decision-support prototype**. It is not a certified structural engineering system and does not replace qualified rescue and structural professionals. Simulated results must never be presented as certified safety assessments.

---

## 3. Product Vision and Objectives

**Vision.** Within the golden hour, tell rescuers *where* someone probably is, *whether the debris above them will hold*, and *how to get to them* — without any network.

| ID | Objective | Source |
|---|---|---|
| OBJ-1 | Localize buried (x, y, z) from multi-channel waveforms, with uncertainty, using elastic/acoustic physics | HB-p38 |
| OBJ-2 | Reject empty-rubble generator decoys (0% false alarms) | HB-p38/39/40 |
| OBJ-3 | Reconstruct/load a 3D rubble scene; extract voids, cavities, entry holes | HB-p39 |
| OBJ-4 | Classify concrete defects (cracks, spalling, exposed rebar) to degrade material strength | HB-p39 |
| OBJ-5 | Label RED keystone vs GREEN safe blocks; compute residual bearing capacity and FoS using real computational mechanics | HB-p38/39/40 |
| OBJ-6 | Route entry-hole-to-victim extraction and shoring points; clearance-verified | HB-p38/39/40 |
| OBJ-7 | Deliver a 100%-offline tactical 3D UI with probability clouds, overlays, shoring pins, live readouts, P2P LAN sync | HB-p38/39 |
| OBJ-8 | Produce `EVAL_REPORT.md` (3D localization error, false-alarm rate, keystone F1, post-shoring FoS), air-gapped | HB-p38 |
| OBJ-9 | Be honest: show uncertainty, assumptions and limits; never overclaim | PROPOSED (safety) |

---

## 4. Problem Statement

HB-p38: Optical, thermal and GHz radar cannot see through 5 m of wet reinforced concrete, and removing a load-bearing keystone can trigger secondary collapse. Rescuers therefore need a system that uses **elastic/acoustic physics**, scores **structural stability before anyone digs**, and runs **fully air-gapped** where infrastructure has failed.

Core engineering challenge (HB-p39): *Part A* — 3D seismic/acoustic TDOA and clutter filter; *Part B* — 3D void, crack-degradation and structural stability engine; *Air-Gapped Field Rescue OS* — unified offline 3D tactical UI with local P2P sync.

---

## 5. Target Users and Stakeholders

| Role | Who | Primary need |
|---|---|---|
| Rescue operator | NDRF/SDRF team member at the site | Import data, run analyses, see where to dig and what to avoid |
| Structural engineer | Advisor on site/remote-on-LAN | Inspect assumptions, material degradation, solver output, override parameters |
| Incident commander | Rescue coordinator | Clear overview, risk state, decision evidence, squad status |
| Technical administrator | Team technologist | Install/offline setup, datasets, sensor configuration, backups, sync setup |
| Judges / evaluators | HackKumbh jury | Run blind files, audit evidence and tests |
| Stakeholders | Disaster response forces; SDG 3, 9, 11, 13 | HB-p38 |

Permissions matrix: §11.2.

---

## 6. Product Scope

### 6.1 In scope — mandatory 24-hour MVP (HB-p39)

| Part | Scope (HB) |
|---|---|
| **A — 3D Seismic/Acoustic TDOA and Clutter Filter** | Ingest multi-channel geophone/piezo/acoustic waveforms (realistic propagation through concrete/mud plus floodwater/generator noise); reject empty-rubble decoys; triangulate 3D (x, y, z); optional live piezo/accelerometer input |
| **B — 3D Void, Crack-Degradation and Structural Stability Engine** | Load/reconstruct 3D collapsed rubble scene; classify concrete defects (cracks, spalling, exposed rebar) to downgrade material strength; run OpenSeesPy / PyBullet / Rapier3D to label RED vs GREEN, compute residual bearing capacity and FoS; route entry-hole-to-victim extraction and shoring points |
| **Air-Gapped Field Rescue OS** | 100% offline unified 3D tactical UI: buried-life probability clouds, entry holes, red/green overlays, shoring pins, local P2P squad sync (Yjs/Automerge over LAN) |

### 6.2 Deliverables (HB-p38)
Working offline system; `EVAL_REPORT.md` with 3D localization error, empty-rubble false-alarm rate, keystone F1, post-shoring FoS (all produced air-gapped); live-stage demo (§20).

### 6.3 Optional (HB)
Live piezo/accelerometer input (Part A); optional hardware (rubric, 10-pt UX criterion). Priority P1.

---

## 7. Explicit Exclusions

Out of scope per HB-p39 (preserved verbatim in meaning):

| ID | Exclusion |
|---|---|
| EX-1 | Claiming satellite imagery, RGB cameras, or GHz radar directly reads heartbeats through 5 m of wet reinforced concrete |
| EX-2 | Full nonlinear 3D continuum FEM of steel rebar yielding across an entire city block |
| EX-3 | Cloud-dependent LLM APIs |
| EX-4 | Generic map-pin CRUD dashboards |

Disqualifiers / hard gates (HB-p39), treated as non-negotiable:

| ID | Gate |
|---|---|
| HG-1 | Any network dependency fails the air-gapped requirement (Airplane Mode / local LAN only) |
| HG-2 | Claiming optical, RGB, thermal or GHz radar reads heartbeats through 5 m of wet reinforced concrete is an invalid modality |
| HG-3 | A false alarm on the empty-rubble generator decoy fails a core gate |
| HG-4 | Failing FoS ≥ 2.0 after recommended shoring fails a core gate |

PROPOSED additional scope decisions (clearly ours): no certified-safety claims; no mobile-native app; no training on blind evaluation files; no real-time multi-site mesh beyond a single LAN segment.

---

## 8. Product Modules and Feature Specifications

Seven modules. Detailed requirements are in §9; algorithms in §15; UI in §16; offline/sync in §17.

```mermaid
flowchart LR
  A[Module A<br/>Life Localization] --> F[Module F<br/>Command UI]
  B[Module B<br/>3D Rubble & Voids] --> D[Module D<br/>Structural Stability]
  C[Module C<br/>Defect Detection] --> D
  B --> E[Module E<br/>Routing & Shoring]
  A --> E
  D --> E
  D --> F
  E --> F
  A --> F
  B --> F
  C --> F
  G[Module G<br/>Offline + P2P Sync] --- F
```

### 8.1 Module A — Seismic and Acoustic Life Localization

| Aspect | Specification |
|---|---|
| Purpose | Estimate buried (x, y, z) of a living being with uncertainty; reject non-life/decoy sources |
| Inputs | Multi-channel waveforms (geophone / piezo / acoustic), per-channel metadata (position, orientation, sample rate, gain/units, timestamp reference, sensor type); optional live stream; velocity model/prior; rubble volume bounds (from Module B, optional) |
| Processing | QC → bandpass → wavelet denoise → GCC-PHAT pairwise delays → consistency checks → 3D TDOA solve under velocity uncertainty → posterior/probability cloud → decoy/clutter tests → decision |
| Outputs | Detection verdict {DETECTED, REJECTED_AS_DECOY, NO_DETECTION, INSUFFICIENT_DATA}; (x, y, z) with covariance/credible region; confidence; probability cloud; evidence package (pairwise delays, peak quality, residuals, spectra, decoy tests); detection history |
| Failure conditions | Too few/invalid channels, clock offset, clipped/NaN data, sensor geometry degenerate, inconsistent delays, solution outside rubble volume, velocity model inconsistent — all produce an explicit status, never a silent number |

**What constitutes a valid detection (PROPOSED, thresholds calibrated on development data only):** all of (1) ≥ 4 valid channels with acceptable QC; (2) ≥ K channel pairs whose GCC-PHAT peak exceeds a peak-to-sidelobe threshold; (3) delay closure (τ₁₂+τ₂₃+τ₃₁ ≈ 0) within tolerance on every usable triplet; (4) the TDOA solve converges with normalised residual below threshold; (5) the solution lies inside the plausible volume (rubble bounds if known; below the surface); (6) no decoy test triggers. Otherwise the system reports the specific failed condition.

**How multiple observations combine:** each pair contributes a likelihood over delay; the product over pairs (with outlier-robust weighting) is evaluated on a 3D grid (and over the velocity prior) to form one posterior. Repeated time windows combine by multiplying/accumulating posteriors, with stationarity of the position as a stated assumption.

**Confidence (PROPOSED):** reported as separate quantities, not one opaque score — *detection confidence* (evidence that a non-decoy coherent source exists) and *localization uncertainty* (credible-region size/covariance). Both shown with the evidence behind them. Calibration of any numeric confidence against ground truth is a test requirement (FR-LOC-010).

**Communicating uncertainty:** probability cloud plus numeric ±; low-confidence or out-of-validated-range results get an amber "uncertain" state and an explicit reason.

**What the module is not:** a generic ML classifier substituting for the signal-processing/physics pipeline (HB: "physics-valid", "velocity modeling"). ESC-50/UrbanSound8K may be used as *clutter material and to calibrate decoy tests*, not as the localizer.

### 8.2 Module B — 3D Rubble Reconstruction and Void Analysis

| Aspect | Specification |
|---|---|
| Purpose | Provide the geometric model for stability, routing and visualization |
| Inputs | 3D collapsed rubble scene (**format OPEN**, see §24); optional block segmentation; victim estimate from Module A |
| Processing | Load/validate → unit/frame normalisation → mesh cleanup → block segmentation → occupancy/SDF → void and cavity extraction → entry-hole detection → clearance map → victim-region association |
| Outputs | Normalised scene; block list (geometry, mass, contacts); void/cavity set; entry-hole candidates; clearance field; traversable-region candidates |
| Failure conditions | Non-manifold/degenerate meshes, wrong units/scale, disconnected components, impossible volumes → explicit validation report |

Coordinate convention (PROPOSED): right-handed, metres, +Z up, origin at a site-defined datum; depth = −Z below the local surface datum; every dataset records its frame and units.

### 8.3 Module C — Concrete Defect Detection and Material Degradation

Three layers must stay distinct everywhere (data model, UI, report):

| Layer | Meaning | Example |
|---|---|---|
| **Detected defect** | Visual evidence in an image, with box, class, confidence | "crack, 0.82" |
| **Estimated degradation** | Assumed reduction in material parameters derived from detections under a documented mapping | "E × 0.7 for this block" |
| **Structurally verified consequence** | Result of the solver using degraded parameters | "displacement 6.2 cm on removal" |

Image detection alone does **not** establish actual load-bearing capacity. Classes (HB-p39): cracks, spallation, efflorescence, exposed rebar, corrosion stains (CODEBRIM; HB's task scope names cracks, spalling, exposed rebar as strength-downgrading).

### 8.4 Module D — Structural Stability and Keystone Analysis (critical)

Purpose: decide, by computation, which blocks are dangerous to disturb and whether the structure (after shoring) can carry a 200 kg rescuer with FoS ≥ 2.0.
Inputs: blocks and contacts (Module B), degraded material parameters (Module C), loads, boundary conditions, shoring candidates. Outputs: per-block RED/AMBER/GREEN with displacement evidence, residual bearing capacity, FoS, shoring recommendation and post-shoring verification, assumptions and validity indicators. Method: §15.4–15.6.

### 8.5 Module E — Safe Entry, Extraction and Shoring Routing

Purpose: from entry holes to the victim region, clearance-verified, structurally-risk-aware path; recommend shoring points. A geometrically valid path is **never** automatically structurally safe. Method: §15.7.

### 8.6 Module F — Air-Gapped Rescue Command Interface

Unified 3D tactical UI. Not a map-pin CRUD dashboard (EX-4). Details §16.

### 8.7 Module G — Offline Operation and P2P Squad Synchronization

Everything works with Wi-Fi/internet disabled; devices on a local LAN share incident state via a CRDT. No cloud, no remote API (EX-3). Details §17.

---

## 9. Functional Requirements

Format: each row gives ID · name and description (with rationale) · inputs → processing → outputs · failure/edge cases · priority · acceptance criteria (AC) · module and references. All numeric thresholds not marked **HB** are **PROPOSED** and are to be calibrated on development data, never on blind files. "Dev set" means synthetic/approved development data (§18.3).

### 9.1 Module A — Localization (FR-LOC)

| ID | Requirement | Inputs → Processing → Outputs | Failure / edge cases | Pri | Acceptance criteria | Ref |
|---|---|---|---|---|---|---|
| FR-LOC-001 | **Multi-channel waveform ingestion.** Load N-channel recordings; rationale: all later steps depend on trustworthy samples. | File(s) + metadata → parse, validate (N ≥ 4, equal duration or declared offsets, finite values, sample rate > 0, declared units) → in-memory recording + QC report | Truncated/corrupt file, mismatched lengths, NaN/Inf, clipping, missing metadata, oversize file → reject with specific error; no partial result | P0 | Valid fixtures load bit-exact; each malformed fixture class yields a distinct error code and no crash | A; ObsPy, SciPy (HB) |
| FR-LOC-002 | **Sensor metadata and calibration assumptions.** Store per-channel position (x,y,z), orientation, type, sample rate, gain/sensitivity, clock reference. | Metadata → validate geometry (non-degenerate, in site frame) → sensor array model | Coplanar/collinear array (poor depth resolution, mirror ambiguity), duplicate positions, unknown gain → warn with GDOP-style quality indicator; refuse if singular | P0 | Degenerate-geometry fixtures flagged; depth-ambiguity warning shown when all sensors coplanar | A |
| FR-LOC-003 | **Signal inspection.** Waveform and spectrum views per channel, SNR estimate, clipping flags. | Recording → time/spectrum views → QC overlay | Very long recordings → decimated display, full-resolution on zoom | P0 | Operator can view any channel's waveform and spectrum; QC flags match injected faults | A, F |
| FR-LOC-004 | **Bandpass filtering.** Zero-phase band-limiting to the source band, configurable. | Raw → SciPy filter (zero-phase to avoid delay bias) → conditioned | Band above Nyquist, unstable filter → rejected parameters | P0 | Filter introduces < 1 sample group-delay difference across channels (test with impulse); SNR improvement reported | A; SciPy (HB) |
| FR-LOC-005 | **Wavelet denoising.** Optional denoising stage evaluated against bandpass-only. | Conditioned → wavelet threshold denoise → denoised | Over-smoothing that shifts onset timing; must be ablation-tested | P1 | Ablation on dev set shows whether denoising lowers median localization error; otherwise disabled by default and documented | A; SciPy/PyWavelets (HB: "wavelet denoising") |
| FR-LOC-006 | **GCC-PHAT delay estimation.** Pairwise TDOA with sub-sample refinement and peak-quality metric. | Two channels → PHAT-weighted cross-correlation, peak pick, parabolic/sinc interpolation → delay, PSR, ±σ | Flat/multi-peak correlation, reverberant tails, band-limited sources → low PSR, pair discarded | P0 | Synthetic pairs with known delay recover it within ≤ 0.1 sample at high SNR; error vs SNR curve recorded for −10…+10 dB | A; GCC-PHAT (HB) |
| FR-LOC-007 | **Delay consistency checks.** Triplet closure and outlier rejection. | Pairwise delays → closure residuals → robust pair weights | Inconsistent pairs → down-weighted/removed with reason; too few left → INSUFFICIENT_DATA | P0 | Injected wrong-delay pair is detected in ≥ the stated fraction of dev trials (target set after measurement) | A |
| FR-LOC-008 | **3D TDOA triangulation.** Solve (x, y, z) from delays and sensor positions under a velocity model. | Delays + array + velocity prior → grid search + nonlinear least-squares refinement → estimate, covariance, residual | Underdetermined (< 4 sensors), geometry ambiguity (mirror above/below plane resolved by below-surface constraint), local minima | P0 | Dev-set mean/median/p90 Euclidean error reported across SNR −5…−10 dB and depth 2–8 m; solver recovers ground truth exactly in the noise-free case | A; SciPy (HB) |
| FR-LOC-009 | **Velocity modelling and heterogeneous media.** Per-medium wave-speed priors (concrete, mud, water-saturated debris), uncertainty marginalised in the solve. | Media map or global prior → likelihood over velocity → posterior | Velocity unknown for the site (OPEN); mis-specified velocity biases range → bias sensitivity test | P0 | Sensitivity table: localization error vs ±X% velocity error recorded; result shows velocity assumption used | A; HB rubric "velocity modeling" |
| FR-LOC-010 | **Confidence and uncertainty.** Separate detection confidence and localization credible region; calibration measured. | Posterior + decoy tests → confidence, covariance, credible volume | Over/under-confident outputs → reliability check | P0 | On dev set, stated 90% credible regions contain ground truth in a measured fraction reported in EVAL_REPORT (no claimed target until measured) | A |
| FR-LOC-011 | **Decoy and clutter rejection.** Reject empty-rubble generator decoys and environmental clutter by physical/statistical tests (stationary harmonic comb from engine rotation, inconsistent or out-of-volume localization, no coherent impulsive source, temporal stationarity). | Recording → decoy tests → verdict + per-test evidence | Real source masked by generator hum (miss) vs decoy mistaken for source (false alarm); trade-off recorded as ROC on dev set | P0 | **0% false alarms on empty-rubble generator decoys (HB)**; number of decoys tested is reported with the rate (a 0% on few cases is weak evidence and stated as such) | A; ESC-50, UrbanSound8K (HB) |
| FR-LOC-012 | **Probability-cloud output.** 3D posterior as voxel/point cloud for UI. | Posterior → thresholded/normalised cloud | Huge grids → adaptive resolution | P0 | Cloud peak coincides with point estimate; integrates to 1 within tolerance | A, F |
| FR-LOC-013 | **Multi-window / multi-observation fusion and detection history.** | Successive windows → fused posterior; stored observation records | Moving/transient sources, clock drift | P1 | Fused error ≤ single-window error on dev set (else feature disabled) | A |
| FR-LOC-014 | **Live piezo/accelerometer input (optional).** Stream samples into the same pipeline. | Serial/LAN stream → ring buffer → windowed analysis | Dropped samples, jitter, device absent → degrade to file mode | P1 | Replayed recorded stream gives identical result to file mode | A (HB: optional) |
| FR-LOC-015 | **Sensor-failure behaviour.** Missing/noisy/miscalibrated/inconsistent sensors handled explicitly. | QC → drop or de-weight channel → re-solve with reduced array | Remaining < 4 → INSUFFICIENT_DATA | P0 | Removing a channel changes status/uncertainty as expected; no silent fallback | A |

### 9.2 Module B — 3D Rubble and Voids (FR-VOID)

| ID | Requirement | Inputs → Processing → Outputs | Failure / edge cases | Pri | Acceptance criteria | Ref |
|---|---|---|---|---|---|---|
| FR-VOID-001 | **Scene ingestion.** Load a 3D collapsed rubble scene; supported formats follow the format decision (OPEN, §24). | File → parse (safe parsers only) → validated mesh/point cloud | Corrupt/huge/non-manifold input, wrong units | P0 | Valid scenes load; malformed set rejected with codes | B; Open3D, Trimesh (HB) |
| FR-VOID-002 | **Geometry representation and frames.** Normalise units, axes, datum. | Scene → transform → canonical frame with recorded provenance | Unknown units → require operator declaration | P0 | Round-trip transform tests exact within 1e-9 m | B |
| FR-VOID-003 | **Block segmentation.** Partition rubble into discrete rigid blocks with mass, volume, contacts. | Mesh → segmentation (or supplied blocks) → block list | Over/under-segmentation; interpenetration | P0 | Total block volume equals scene volume within tolerance; each block watertight | B, D |
| FR-VOID-004 | **Void and cavity extraction.** | Scene → voxelise/SDF → connected empty regions → cavity set with volume, extent | Tiny gaps vs real cavities (min-size threshold) | P0 | On synthetic scenes with constructed cavities, all cavities ≥ min size recovered, none invented (counts and IoU reported) | B; Open3D/Trimesh (HB) |
| FR-VOID-005 | **Entry-hole detection.** Openings connecting a cavity to the exterior. | Cavity set + exterior → candidate entry holes with size/position | Holes narrower than rescuer clearance flagged non-traversable | P0 | Constructed entries recovered; rubric "accurate hole/cavity extraction" metric reported | B (HB rubric) |
| FR-VOID-006 | **Clearance estimation.** Distance-to-obstacle field along candidate traversable regions. | SDF → clearance map | Resolution limits | P0 | Clearance error vs analytic geometry ≤ voxel size | B, E |
| FR-VOID-007 | **Victim-region association.** Link localization posterior to nearest cavities/blocks. | Posterior + cavities → candidate victim regions with probability | Victim estimate inside solid rubble (not in a void) → report as "within solid; void access uncertain" | P0 | Association correct on constructed scenes; probability mass accounted | A, B |

### 9.3 Module C — Defects (FR-DEF)

| ID | Requirement | Inputs → Processing → Outputs | Failure / edge cases | Pri | Acceptance criteria | Ref |
|---|---|---|---|---|---|---|
| FR-DEF-001 | **Defect detection.** Detect cracks, spalling, exposed rebar (and efflorescence, corrosion stains where supported) with box, class, confidence. | Image(s) → offline detector → detections | Low light, blur, domain shift from CODEBRIM bridge imagery to rubble | P0 (crack, spalling, rebar) / P1 (other classes) | Precision/recall per class on the held-out CODEBRIM split reported; behaviour on non-CODEBRIM images reported separately as generalisation | C; CODEBRIM (HB) |
| FR-DEF-002 | **Defect localisation and overlay.** Box visualisation; mapping to block surfaces. | Detections + camera/block association → per-block defect list | Image-to-3D registration absent → defects attached manually or marked "unlocated" | P0 | Each defect shows source image, box, class, confidence; unlocated ones are visibly distinct | C, F |
| FR-DEF-003 | **Severity and confidence.** Severity from size/extent classes; confidence from detector. | Detection → severity grade | Calibration unknown | P0 | Severity grade documented and reproducible; low-confidence items shown as such | C |
| FR-DEF-004 | **Degradation mapping.** Defect → material-parameter knockdown (stiffness, strength, section loss) via a **documented table with cited sources** (PROPOSED values live in a versioned parameter file; sources TO VERIFY). | Defects → degraded E, f′c, friction, section | Unsourced factors must not be hidden defaults; operator/engineer may override | P0 | Every knockdown has a source or is labelled "assumption"; changing it changes solver output (test) | C→D (HB: "downgrade material strength") |
| FR-DEF-005 | **Handoff to structural analysis.** Degraded parameters per block into Module D, with provenance. | Parameter set → solver input | Missing defects → nominal material, stated | P0 | Solver input records contain parameter provenance | C, D |
| FR-DEF-006 | **Dataset handling.** CODEBRIM train/val/test split policy and licence record. | Dataset → documented splits | Licence/terms unknown (TO VERIFY) | P1 | Split files versioned; no test leakage | CODEBRIM (HB) |

### 9.4 Module D — Structural Stability (FR-STR)

| ID | Requirement | Inputs → Processing → Outputs | Failure / edge cases | Pri | Acceptance criteria | Ref |
|---|---|---|---|---|---|---|
| FR-STR-001 | **Structural model build.** Blocks, contacts, materials, supports/boundary conditions into solver inputs. | Module B/C → model | Floating blocks, missing ground support → validation error | P0 | Model validator catches ungrounded/overlapping bodies; model serialised for audit | D |
| FR-STR-002 | **Material properties and assumptions.** Density, modulus, strength, friction/restitution per material, versioned, sourced. | Parameter file → model | Unknown material → require engineer input | P0 | Parameters carry source/assumption tag; displayed in UI | D |
| FR-STR-003 | **Loads.** Dead load (gravity) and rescuer load (**200 kg ⇒ 1962 N at g = 9.81 m/s², HB 200 kg**), at operator-chosen location(s). | Load scenario → applied forces | Load position off structure; dynamic effects (OPEN: static vs dynamic factor) | P0 | 200 kg load reproduces exactly 1962 N static; scenario stored with results | D (HB) |
| FR-STR-004 | **Rigid-body stability simulation.** Gravity settling and collapse of the block assembly. | Model → PyBullet (or Rapier3D) run → displacement time history | Non-convergence, tunnelling, jitter; fixed timestep/seed for determinism | P0 | Stable assembly stays within settling tolerance; known unstable assembly collapses; run is bit-reproducible on same machine | D; PyBullet/Rapier3D (HB) |
| FR-STR-005 | **Element-level structural analysis.** Load-bearing elements analysed with beam/shell/solid FE for stress/capacity using degraded properties (scoped, not city-block nonlinear FEM — EX-2). | Elements + loads → OpenSeesPy → deflection, utilisation | Convergence failure → reported, no fabricated result | P0 | Matches closed-form cantilever/column checks within stated tolerance | D; OpenSeesPy (HB) |
| FR-STR-006 | **Keystone-removal simulation.** For each candidate block, remove it and measure collapse displacement. | Baseline + block id → run → displacement metric | Cascading collapse; defined measure of displacement (OPEN §24) | P0 | Constructed keystone case labelled RED; non-structural block GREEN; displacement values stored per block | D (HB definition) |
| FR-STR-007 | **RED/GREEN classification.** **RED Keystone = removal triggers collapse displacement > 5 cm (HB)**; GREEN = below threshold under the sensitivity analysis. | Per-block displacement → label | Displacement near 5 cm → AMBER (FR-STR-011) | P0 | Labels follow the rule exactly; threshold is a named constant 0.05 m | D (HB) |
| FR-STR-008 | **Keystone F1.** Precision/recall/F1 against ground-truth keystones; false-GREEN count reported separately as a safety metric. | Labels + ground truth → metrics | Ground-truth source for blind cases OPEN | P0 | F1 computed by a tested function; confusion matrix in EVAL_REPORT | D (HB metric) |
| FR-STR-009 | **Residual bearing capacity.** Maximum additional load at a point/region before failure criterion. | Model + incremental load factor → capacity | Failure criterion choice | P0 | Capacity for analytic cases within stated tolerance | D (HB output) |
| FR-STR-010 | **Factor of Safety.** FoS defined and documented (capacity ÷ demand; load-factor-to-failure on rescuer load) — definition fixed by a recorded decision before implementation (OPEN §24). | Capacity + demand → FoS | Multiple failure mechanisms → FoS = min over mechanisms, reported with the governing one | P0 | FoS for hand-calculable cases matches closed form; governing mechanism shown | D (HB) |
| FR-STR-011 | **Amber / uncertain classification.** Handbook rubric asks for Red/Amber/Green clarity. AMBER = displacement within a defined band below 5 cm **or** classification changes under parameter sensitivity (friction, density, defect knockdown ranges). | Sensitivity runs → label | Excess AMBER reduces usefulness; fraction reported | P0 | A block whose label flips under sensitivity is AMBER; UI explains why | D, F (HB rubric) |
| FR-STR-012 | **Shoring recommendation.** Propose shoring locations that reduce displacement/raise FoS. | Results → candidate props → re-simulate → ranked set | No shoring achieves FoS ≥ 2.0 → report failure, do **not** claim success | P0 | Recommended shoring is applied in the model and re-verified (FR-STR-013) | D, E |
| FR-STR-013 | **Post-shoring verification.** Re-run stability with shoring and 200 kg load; **FoS ≥ 2.0 (HB)**. | Shored model → FoS | FoS < 2.0 → "NOT VERIFIED" state, blocks the "safe to proceed" indicator | P0 | Pass requires computed FoS ≥ 2.0 with the 1962 N load; evidence stored | D (HB) |
| FR-STR-014 | **Assumptions, limits and warning.** Every result lists assumptions, validity indicators, and the notice "Decision-support estimate — not a certified safety assessment." | Run → result card | Warning must not be dismissible permanently | P0 | Warning present in UI and in exports; assumptions list non-empty | D, F |
| FR-STR-015 | **Throughput.** Keystone sweep must complete fast enough for a live demo (rubric: "fast simulation throughput"). | N blocks → parallel/early-terminated runs | Time budget exceeded → progress and partial results labelled | P0 | Wall-clock per sweep measured and recorded (target PROPOSED after first measurement) | D (HB rubric) |

### 9.5 Module E — Routing and Shoring (FR-ROUTE)

| ID | Requirement | Inputs → Processing → Outputs | Failure / edge cases | Pri | Acceptance criteria | Ref |
|---|---|---|---|---|---|---|
| FR-ROUTE-001 | **Entry-to-victim pathfinding.** 3D obstacle-aware path from an entry hole to the victim region. | Voxel/SDF + entry + victim → A\* (grid) or RRT\* (continuous) → path | No path exists → report "no clearance-verified route" | P0 | Finds a path in constructed scenes when one exists; reports none when blocked | E; A\*, RRT\* (HB) |
| FR-ROUTE-002 | **Clearance verification.** Every path point has clearance ≥ rescuer envelope (parameter; default OPEN). | Path + SDF → min clearance | Narrow squeezes | P0 | Reported minimum clearance equals independently computed value | E (HB rubric) |
| FR-ROUTE-003 | **Structural-risk-aware cost.** Cost includes proximity to RED blocks and AMBER penalties; paths must not require disturbing RED keystones. | Route + risk labels → cost / hard constraints | Geometry-only shortest path through RED zone must be rejected | P0 | Test scene: shortest geometric path crosses a RED block; chosen path avoids it | E, D |
| FR-ROUTE-004 | **Structural verification of route.** Path load (rescuer) re-checked with the stability model; route marked GEOMETRY-OK / STRUCTURE-VERIFIED separately. | Path → load scenario → FoS | Not verified → warning | P0 | A route is never shown "safe" unless verified | D, E |
| FR-ROUTE-005 | **Shoring points on route.** Place shoring pins; link to FR-STR-012/013. | Risk map + route → pins | Conflicts with route clearance | P0 | Pins appear in 3D, each with its FoS effect | E, D, F |
| FR-ROUTE-006 | **Feasibility and uncertainty.** Route inherits localization uncertainty and defect/solver uncertainty. | Posterior → alternative targets/routes | High uncertainty → alternatives offered | P1 | Routes to the credible-region extremes computed | E |
| FR-ROUTE-007 | **Recalculation on change.** New geometry, new analysis or new victim estimate invalidates and recomputes. | Change event → dependency invalidation → rerun | Stale results must be visibly marked | P0 | Changing an input marks dependent results STALE until recomputed | E, G |
| FR-ROUTE-008 | **Route requiring block removal.** Allow routes that remove GREEN blocks, re-simulating each removal. | Candidate removals → sim | Cascading risk | P1 | Removal sequence verified step by step | E, D |

### 9.6 Module F — Command UI (FR-UI)

| ID | Requirement | Behaviour | Pri | Acceptance criteria | Ref |
|---|---|---|---|---|---|
| FR-UI-001 | **3D scene.** Render rubble, blocks, voids, entries with orbit/zoom/slice. | Three.js scene from local data only | P0 | Loads a reference scene offline; interactive frame rate target PROPOSED after measurement | HB Three.js/Deck.gl |
| FR-UI-002 | **Probability cloud and victim estimate.** Cloud, point estimate, credible region, confidence. | Overlay toggles | P0 | Peak of cloud equals estimate in the UI | HB |
| FR-UI-003 | **Red/Amber/Green overlay.** Block colouring from computed labels only, with legend and "why" panel. | Click block → displacement, assumptions | P0 | Colours cannot be set manually; every colour traces to a result record | HB rubric |
| FR-UI-004 | **Defect overlays.** Cracks/spalling/rebar boxes on source images and on blocks. | Layer toggle | P0 | Defect → source image link works | HB |
| FR-UI-005 | **Route and shoring display.** Path, clearance, shoring pins, verified/unverified styling. | Layers | P0 | Pins and route match solver outputs | HB |
| FR-UI-006 | **Live waveform and force readouts.** Streaming waveform panel; load/force/displacement gauges. | Panels | P0 | Waveform from a replayed recording renders in sync with analysis | HB rubric |
| FR-UI-007 | **FoS display.** FoS value, governing mechanism, pass/fail vs 2.0, scenario. | Panel | P0 | Value equals the stored result | HB |
| FR-UI-008 | **Alerts and warnings.** Prioritised: decoy rejected, low confidence, stale result, sync lost, not-certified notice. | Alert centre | P0 | Each defined alert fires on its trigger | PROPOSED |
| FR-UI-009 | **Evidence inspection.** Any result opens its evidence (delays, spectra, runs, parameters). | Drill-down | P0 | Evidence record exists for every displayed number | PROPOSED |
| FR-UI-010 | **Incident overview and status.** Incident summary, squad devices, sync state, task state. | Dashboard strip | P0 | Reflects state across two devices | HB |
| FR-UI-011 | **Field usability.** Large controls, high contrast, colour-independent risk coding (shape/label as well as colour), glove-friendly targets (PROPOSED), dark theme. | Design system | P1 | Checklist review passes; risk is distinguishable in greyscale | PROPOSED |

### 9.7 Module G — Offline and Sync (FR-OFF)

| ID | Requirement | Behaviour | Pri | Acceptance criteria | Ref |
|---|---|---|---|---|---|
| FR-OFF-001 | **Zero network dependency.** No runtime network calls; no CDN/fonts/telemetry; all models and datasets local. | Static analysis + runtime guard | P0 | Full demo passes with Wi-Fi off and all network interfaces blocked; a test fails on any outbound connection | HG-1 |
| FR-OFF-002 | **Offline startup.** Cold start without network. | Single documented start procedure | P0 | Starts from a clean machine with only the offline bundle | HB |
| FR-OFF-003 | **Local storage and persistence.** Incidents, recordings, runs, results stored locally with integrity hashes. | Embedded local store + content-addressed files | P0 | Data survives restart; hash mismatch detected | PROPOSED |
| FR-OFF-004 | **LAN peer discovery and sync.** Peers on the same LAN share incident state via a CRDT (Yjs or Automerge). | Local relay or direct peers; no internet | P0 | Two devices converge on identical state after concurrent edits | HB Yjs/Automerge |
| FR-OFF-005 | **What is synchronised.** Annotations, incident metadata, result summaries and references; large artifacts transferred as hashed bundles. | Sync policy | P0 | Bundle with wrong hash rejected | PROPOSED |
| FR-OFF-006 | **Conflict handling.** Annotations merge by CRDT; analysis results are immutable, versioned, never merged field-wise. | Policy | P0 | Concurrent annotation edits merge deterministically; conflicting results coexist as separate runs | PROPOSED |
| FR-OFF-007 | **Disconnect and recovery.** Work continues offline; reconnect converges. | Queue and merge | P0 | Disconnect/reconnect test converges without data loss | HB rubric "clean offline squad sync" |
| FR-OFF-008 | **Sync status indicator.** Connected/peers/last sync/pending changes. | UI element | P0 | State matches actual connectivity | HB |
| FR-OFF-009 | **LAN security.** Localhost default; LAN sharing explicit opt-in with a session token; Origin and size limits. | Config | P0 | Unauthenticated peer cannot read or write | THREAT_MODEL |
| FR-OFF-010 | **Incident report export.** Offline export (PDF/HTML/JSON) with results, assumptions, evidence, version info. | Export | P1 | Export contains the not-certified notice and run provenance | PROPOSED |

### 9.8 Evaluation (FR-EVAL)

| ID | Requirement | Behaviour | Pri | Acceptance criteria | Ref |
|---|---|---|---|---|---|
| FR-EVAL-001 | **EVAL_REPORT.md generator.** One command, offline, produces the report. | Script | P0 | Report regenerates identically from the same inputs and seeds | HB-p38 |
| FR-EVAL-002 | **Localization metrics.** Euclidean error (m) per case and aggregate over the blind set (**15 cases, 2–8 m, −5 to −10 dB, HB**). | Metric code | P0 | Metric unit-tested against hand-computed cases | HB-p39 |
| FR-EVAL-003 | **False-alarm metric.** Rate on decoys, with the number of decoys. | Metric code | P0 | Correct on constructed confusion cases | HB |
| FR-EVAL-004 | **Keystone F1 and post-shoring FoS metrics.** | Metric code | P0 | Correct on constructed cases | HB |
| FR-EVAL-005 | **Blind-data hygiene.** Blind files are never used for tuning; access is logged. | Process + tooling | P0 | Evaluation run records data hashes; dev and blind directories are separate | PROPOSED |

---

## 10. Non-Functional Requirements

Mandatory (HB) criteria are marked **HB**; every number marked PROPOSED must be validated against measurement before being treated as a target.

| ID | Category | Requirement | Status |
|---|---|---|---|
| NFR-OFF-1 | Offline availability | Entire stack runs with Wi-Fi/internet disabled; no network dependency of any kind | **HB (HG-1)** |
| NFR-OFF-2 | Offline | Offline installation from a prefetched bundle, hash-verified | PROPOSED |
| NFR-REL-1 | Reliability | A failed analysis never produces a plausible-looking wrong result; it returns an explicit failure state | PROPOSED |
| NFR-REL-2 | Reliability | Application recovers its state after abrupt power loss without corrupting stored incidents | PROPOSED |
| NFR-PERF-1 | Performance | "Fast simulation throughput" is judged (HB rubric); concrete limits to be set after the first benchmark on the reference laptop | HB (qualitative) / numbers PROPOSED |
| NFR-PERF-2 | Latency | UI stays interactive during analyses (analyses run off the UI thread with progress) | PROPOSED |
| NFR-RES-1 | CPU/memory | Runs on a single field laptop without GPU requirement; the reference hardware is recorded in the report | PROPOSED |
| NFR-INT-1 | Data integrity | Raw inputs immutable; derived data carries input hashes, parameters and software versions | PROPOSED |
| NFR-REP-1 | Reproducibility | Fixed seeds and deterministic solver settings; same inputs → same results on same machine | PROPOSED |
| NFR-FT-1 | Fault tolerance | Sensor/peer/network loss degrades gracefully with visible status | PROPOSED |
| NFR-MOD-1 | Modularity | Algorithm packages have no web imports; every module testable without the server | PROPOSED |
| NFR-MNT-1 | Maintainability | Two developers can explain every module (CODEBASE_GUIDE) | PROPOSED |
| NFR-UX-1 | Field usability | Risk state understandable in one glance; colour-independent coding | HB rubric ("unmistakable Red/Amber/Green") |
| NFR-ACC-1 | Accessibility | Contrast, text size, non-colour cues | PROPOSED |
| NFR-SEC-1 | Security | Untrusted inputs validated; safe parsers only; LAN opt-in with token | PROPOSED |
| NFR-PRIV-1 | Privacy | No personal data stored beyond operator ids; exports redact identifiers on request | PROPOSED |
| NFR-AUD-1 | Auditability | Every displayed result is traceable to inputs, parameters, versions, operator, time | PROPOSED |
| NFR-SYNC-1 | Sync reliability | Replicas converge after any partition; verified by property tests | PROPOSED |
| NFR-DEG-1 | Graceful degradation | Missing optional pieces (live sensor, peers, defect images) disable only dependent features | PROPOSED |
| NFR-HONEST-1 | Honesty | The UI and exports carry the not-certified notice; no hardcoded results | PROPOSED (safety) |

---

## 11. User Stories and End-to-End Workflows

### 11.1 Roles and permissions

| Capability | Operator | Engineer | Commander | Admin |
|---|---|---|---|---|
| Create/open incident | ✔ | ✔ | ✔ | ✔ |
| Import scene / sensor data | ✔ | ✔ | — | ✔ |
| Run signal / structural analysis | ✔ | ✔ | — | — |
| Edit material and degradation parameters | — | ✔ | — | ✔ |
| Annotate | ✔ | ✔ | ✔ | — |
| Accept/dismiss a warning | — | ✔ | ✔ | — |
| Approve a route for use | — | ✔ | ✔ | — |
| Configure sync, devices, bundles | — | — | — | ✔ |
| Export report | ✔ | ✔ | ✔ | ✔ |

Offline identity: a local operator profile with a role; no external identity provider. Strength of local authentication is OPEN (PROPOSED: device-local PIN, not a security boundary against physical access).

### 11.2 User stories (samples; each links to FRs)

| ID | Story | FRs |
|---|---|---|
| US-1 | As an operator I load sensor recordings and see QC flags so I know whether I can trust the analysis | FR-LOC-001..003 |
| US-2 | As an operator I see an estimated victim position with uncertainty so I know where to focus | FR-LOC-008..012, FR-UI-002 |
| US-3 | As a commander I see a generator decoy rejected, with the reason, so I don't dig an empty spot | FR-LOC-011 |
| US-4 | As an engineer I inspect defects and the degradation assumptions so I can challenge them | FR-DEF-*, FR-STR-002 |
| US-5 | As an operator I see which blocks are RED keystones so I never remove them | FR-STR-006..007, FR-UI-003 |
| US-6 | As a commander I get an extraction route and shoring, marked verified or unverified | FR-ROUTE-*, FR-STR-012..013 |
| US-7 | As a squad member my annotations appear on a colleague's tablet with no internet | FR-OFF-004..008 |
| US-8 | As a judge I run the blind files in Airplane Mode and get EVAL_REPORT.md | FR-EVAL-*, FR-OFF-001 |

### 11.3 Workflows

For each: actions → system responses → decision points → errors → outputs.

| # | Workflow | Steps and decisions | Errors | Output |
|---|---|---|---|---|
| W1 | Create/open incident | Name, site datum, units; or reopen from local store | Corrupt store → integrity error, restore from last good snapshot | Incident record |
| W2 | Import rubble scene | Choose file → validation report → confirm frame/units → segmentation | Invalid mesh → blocking report | Scene, blocks |
| W3 | Import sensor data | Choose recording + metadata → QC → fix/skip channels | Missing metadata → blocked until supplied | Validated recording |
| W4 | Run signal analysis | Select band/velocity prior → run → status | INSUFFICIENT_DATA; DECOY | Detection, cloud, evidence |
| W5 | Inspect victim locations | Orbit, toggle cloud, open evidence | — | Annotated candidate regions |
| W6 | Inspect defects | Import images → detect → link to blocks → review | Low confidence / unlocated | Defect list |
| W7 | Run stability analysis | Choose load scenario (default 200 kg) → run | Non-convergence → explicit failure | Run record |
| W8 | Identify keystones | Run sweep → RED/AMBER/GREEN | Time budget exceeded → partial labelled | Labels, F1 (if ground truth) |
| W9 | Entry and extraction routes | Select victim region → compute → review clearance and risk | No route | Route + verification state |
| W10 | Shoring and verification | Recommend → apply → re-verify at 200 kg | FoS < 2.0 → NOT VERIFIED | Shoring, FoS |
| W11 | Review evidence | Open any result → evidence, assumptions, versions | — | Audit view |
| W12 | Sync squad | Join LAN session → converge → resolve duplicate annotations | Peer lost → continue locally | Shared state |
| W13 | Export report | Choose content → export offline | — | Report file |

```mermaid
flowchart TD
  S([Start offline]) --> I[Create/open incident]
  I --> SC[Import rubble scene]
  I --> SN[Import sensor data]
  SN --> LOC[Run signal analysis]
  LOC -->|decoy / insufficient| W1[[Warn operator]]
  LOC -->|detected| V[Inspect victim estimate]
  SC --> DEF[Inspect defects]
  DEF --> STR[Run stability + keystone sweep]
  SC --> STR
  STR --> R[Route + shoring]
  V --> R
  R --> VER{Post-shoring FoS ≥ 2.0 at 200 kg?}
  VER -->|yes| OK[Mark STRUCTURE-VERIFIED]
  VER -->|no| NV[Mark NOT VERIFIED]
  OK --> SY[Sync to squad]
  NV --> SY
  SY --> EX[Export report]
```

---

## 12. Data Model and Information Architecture

Technology-agnostic. Conventions: SI units (m, s, kg, N, Pa); right-handed frame, +Z up; timestamps UTC ISO-8601 plus monotonic sample time; every record has `id`, `created_at`, `created_by`, `software_version`, `input_hashes[]` (provenance).

| Entity | Key fields | Relationships / rules |
|---|---|---|
| Incident | id, name, site_datum (frame, units), status | 1—* Scene, Sensor, Recording, AnalysisRun, Annotation, SyncState |
| Operator | id, display_name, role | creates records; no credentials stored in P0 |
| Sensor | id, type (geophone/piezo/acoustic/accelerometer), position (x,y,z), orientation, sensitivity, sample_rate, calibration_note | belongs to Incident; position must lie in site frame |
| SensorRecording | id, sensor_ids[], start_time, duration, file_hash, units, QC{clipping, NaN%, SNR_est} | 1—* Waveform; immutable |
| Waveform | recording_id, channel, samples ref, fs | immutable |
| Detection | id, recording_id, window, verdict, confidence, decoy_tests{test: result}, evidence_ref | 1—0..1 LocalizationEstimate |
| LocalizationEstimate | id, detection_id, position (x,y,z), covariance 3×3, credible_region, velocity_prior, posterior_ref | validity range flag (inside/outside 2–8 m validated range) |
| RubbleScene | id, source_file_hash, frame, units, validation_report | 1—* Block, Void, EntryPoint |
| Block | id, geometry_ref, volume, mass, material_id, contacts[], defects[] | classification per run |
| StructuralMaterial | id, name, density, E, f′c, friction, source, assumption_flag, version | referenced by Block |
| ConcreteDefect | id, image_ref, box, class, confidence, severity, block_id?, located(bool) | → DegradationEstimate |
| DegradationEstimate | defect_ids[], mapping_version, parameter_changes, source_or_assumption | → feeds AnalysisRun |
| LoadScenario | id, dead_load, rescuer_mass_kg (default 200), g, application_points[], static_or_dynamic | HB 200 kg |
| AnalysisRun | id, scene_id, scenario_id, material_set, solver (OpenSeesPy/PyBullet/Rapier3D), solver_version, seed, status, duration, params | 1—* KeystoneClassification, FoSResult; immutable |
| KeystoneClassification | run_id, block_id, displacement_m, label (RED/AMBER/GREEN), sensitivity_band, evidence_ref | threshold 0.05 m |
| ShoringRecommendation | id, run_id, positions[], capacity_assumption, effect_on_FoS | → FoSResult(post) |
| FoSResult | id, run_id, value, governing_mechanism, load_scenario_id, verified(bool), pre/post_shoring | verified only if value ≥ 2.0 |
| EntryPoint | id, scene_id, position, opening_size, traversable(bool) | |
| ExtractionRoute | id, entry_id, target_region, polyline, min_clearance, risk_cost, geometry_ok, structure_verified, planner (A*/RRT*) | stale flag on change |
| Annotation | id, target(ref), text/geometry, author, vector_clock/CRDT meta | CRDT-synced |
| SyncState | peer_id, last_seen, pending_ops, status | per device |
| EvaluationRun | id, case_ids, data_hashes, metrics{loc_error, false_alarm, keystone_F1, post_shoring_FoS}, report_path | produces EVAL_REPORT.md |

Validation rules: no AnalysisRun without its scene, scenario and material set; no `structure_verified = true` without a FoSResult ≥ 2.0 for that route's load scenario; no RED/GREEN label without a run and displacement value; every Annotation target must exist or be marked orphaned.

---

## 13. System Architecture

PROPOSED decomposition (stack in §14.3; repository currently contains docs only — no source code exists to conflict with).

```mermaid
flowchart TB
  subgraph Device[Field laptop - offline]
    subgraph UI[Frontend: Three.js UI + CRDT client]
      VIEW[3D views / panels]
      CRDT[Yjs or Automerge doc]
    end
    subgraph API[Local API + job runner]
      JOBS[Job manager / progress]
      STORE[(Local store + content-addressed files)]
    end
    subgraph CORE[Algorithm packages - no web imports]
      SIG[signal]
      LOC[localization + decoy]
      GEO[geometry + voids]
      DEF[defects]
      STR[structural: PyBullet/OpenSeesPy]
      PLAN[routing + shoring]
    end
  end
  SENS[(Sensors / files)] --> API
  VIEW <--> API
  CRDT <-->|LAN only| PEERS[(Other squad devices)]
  API --> CORE
  CORE --> STORE
```

```mermaid
flowchart LR
  W[Waveforms] --> Q[QC] --> F[Bandpass/Wavelet] --> G[GCC-PHAT] --> C[Consistency] --> T[TDOA solve + velocity prior] --> P[Posterior cloud]
  F --> D[Decoy tests]
  T --> D
  D --> V{Verdict}
  P --> V
  V --> OUT[(Detection + evidence)]
```

```mermaid
flowchart LR
  M[Rubble mesh] --> SEG[Blocks + contacts]
  IMG[Defect images] --> DET[Defect detector] --> DEG[Degradation map]
  SEG --> MODEL[Structural model]
  DEG --> MODEL
  MODEL --> BASE[Baseline settle]
  BASE --> SWEEP[Keystone sweep: remove each block]
  SWEEP --> LAB[RED / AMBER / GREEN]
  LAB --> SHORE[Shoring candidates]
  SHORE --> VER[Re-run with 200 kg load]
  VER --> FOS{FoS ≥ 2.0?}
  FOS -->|yes| OK[Verified]
  FOS -->|no| NO[Not verified / iterate]
```

```mermaid
sequenceDiagram
  participant A as Device A
  participant R as LAN relay (local)
  participant B as Device B
  A->>R: join session (token)
  B->>R: join session (token)
  A->>A: edit annotation (offline ok)
  A-->>R: CRDT update
  R-->>B: CRDT update
  B->>B: merge, update UI
  Note over A,B: Partition: both continue locally
  A-->>B: on reconnect, exchange missing updates, converge
```

Cross-cutting: structured local logging (no secrets, no network sinks); error handling returns typed failure states; job runner isolates long solver runs; persistence in an embedded local store with hashed files (specific database not chosen — none exists in the repo); rendering from local assets only; sensor ingestion via a file adapter (P0) and a stream adapter (P1).

---

## 14. Datasets, Technical References, and Recommended Stack

Every item below is named in the handbook (HB-p38/p39). Nothing was substituted. URLs, versions, licences and dataset sizes not stated in the handbook are **TO VERIFY**; none are asserted here. Local availability on the development machine was checked on 2026-12-18: NumPy, SciPy, PyWavelets, OpenCV and FastAPI are present; **ObsPy, OpenSeesPy, PyBullet, Open3D and Trimesh are not installed**; `cargo`/Rust is absent (affects Rapier3D).

### 14.1 Seismic, Acoustic and Macro Pre-Triage (HB-p39)

| Item | Type | Role in system | Module | Provides / processes | Contribution | Limitations / suitability |
|---|---|---|---|---|---|---|
| ObsPy | Library | Read/handle seismic waveform formats and metadata; trace utilities | A | Waveform I/O (e.g. miniSEED-class formats — TO VERIFY), instrument handling | Ingestion helper if the sensor files use seismological formats | Not installed locally; only needed if input format requires it (format OPEN) |
| SciPy | Library | FFT, filtering, optimisation, signal tools | A | Bandpass, correlation, least squares | Core of GCC-PHAT, filtering, TDOA refinement | General-purpose; algorithms must be written and tested by us |
| GCC-PHAT TDOA | Algorithm | Pairwise delay estimation | A | Delay, peak quality | Primary localization front-end | Degrades with reverberation, narrowband sources and very low SNR; mitigated by band-limiting and pair weighting |
| Bandpass filtering | Algorithm | Isolate the source band | A | Conditioned signal | SNR improvement | Wrong band removes source energy |
| Wavelet denoising | Algorithm | Reduce broadband noise | A | Denoised signal | Optional SNR gain | Can distort onset timing; ablation required (FR-LOC-005) |
| ESC-50 | Dataset | Environmental-sound clutter (water, engine-type classes) to synthesise noise and calibrate decoy tests | A | Short labelled audio clips | Development/test noise material | Airborne audio, not through-concrete elastic data; licence and class list TO VERIFY; not a victim dataset |
| UrbanSound8K | Dataset | Engine/urban clutter material | A | Labelled urban sound clips | Generator/engine-like noise for decoy and noise-robustness tests | Same caveats as ESC-50; terms TO VERIFY |
| Landslide4Sense | Dataset | **Macro-level pre-triage context** (landslide-affected area imagery) | B/F (context) | Multi-band satellite imagery with landslide labels (TO VERIFY) | Optional site-level hazard context in the UI | **Not an under-debris or heartbeat dataset.** Using it to claim sub-surface sensing would violate HG-2/EX-1 |
| RescueNet | Dataset | **Macro-level post-disaster UAV imagery** for damage context | B/F (context) | UAV images with damage labels (TO VERIFY) | Optional pre-triage view of damaged buildings | **Not a source of buried-life signals.** Same restriction as above |

Position on Landslide4Sense and RescueNet (PROPOSED): P2 context layers only; excluded from P0 so they cannot be mistaken for life detection.

### 14.2 Concrete Structural Defect Dataset (HB-p39)

**CODEBRIM** — 5,354 annotated boxes across cracks, spallation, efflorescence, exposed rebar, corrosion stains (HB). Other properties (image count, resolution, licence, official splits, URL) are **TO VERIFY**.

| Aspect | Specification |
|---|---|
| Role | Training/validation/testing of the offline defect detector (FR-DEF-001) |
| Annotation use | Bounding boxes with class labels → detector training and evaluation; the five classes map to our defect taxonomy |
| Splits (PROPOSED) | Use official splits if they exist (TO VERIFY); otherwise a fixed, seeded, versioned split stored in the repo; no image appears in two splits; test split touched only for final reporting |
| Link to degradation | Detected class + extent → documented knockdown table (FR-DEF-004). CODEBRIM provides **visual** labels only, not measured strength, so strength reduction is an assumption, never a measurement |
| Limitations | Imagery is of bridge-type concrete surfaces; collapsed-rubble imagery (dust, occlusion, debris) is a domain gap; box annotations give no crack width; class imbalance likely |
| Generalisation risk | Report CODEBRIM-test metrics and, separately, results on any rubble-like images we obtain; do not claim rubble performance from CODEBRIM-test alone |

### 14.3 Computational Mechanics and 3D Stack

Distinction: **named by handbook** vs **PROPOSED choice for this implementation**. Nothing is mandatory except that real computational mechanics from the named set is used (HB rubric: "Real computational mechanics (OpenSeesPy/PyBullet/Rapier3D)").

| Technology | Intended use | Module | Status in our plan | Why / integration | Limitations |
|---|---|---|---|---|---|
| OpenSeesPy | Structural FEA of load-bearing elements: deflection, utilisation, residual capacity with degraded materials | D | **PROPOSED primary (element-level)** | Matches the handbook's FEA role; scoped to elements, not city-block nonlinear FEM (EX-2) | Not installed; Python 3.13 / arm64 wheel availability TO VERIFY |
| PyBullet | 3D rigid-body collapse, keystone-removal displacement | D | **PROPOSED primary (collapse)** | Python-native; matches "PyBullet or Rapier3D"; deterministic stepping with fixed seed | Not installed; wheel/build on Python 3.13 / arm64 TO VERIFY; rigid blocks, approximate contact friction |
| Rapier3D | Alternative rigid-body engine | D | **Alternative** | Rust engine; use only if PyBullet fails the spike | Rust toolchain absent; Python binding maturity TO VERIFY |
| Open3D | Point-cloud/mesh processing, voxelisation, cavity extraction | B | **PROPOSED** (use one of Open3D/Trimesh as primary; both optional) | Geometry operations named in HB | Not installed; large dependency |
| Trimesh | Mesh loading, watertightness, volume/mass, contact queries | B | **PROPOSED** | Lightweight mesh toolkit | Not installed; some ops need optional extras |
| A\* | Grid/voxel shortest path | E | **PROPOSED P0 planner** | Deterministic, easy to verify; admissible with clearance constraint | Resolution-limited |
| RRT\* | Sampling-based asymptotically-optimal planning | E | **PROPOSED P1** (named in HB) | Continuous space, narrow passages | Stochastic; needs seeded runs and path smoothing |
| Three.js | 3D rendering in browser | F | **PROPOSED primary** | WebGL, vendored for offline | Large scenes need LOD |
| Deck.gl | Geospatial/large-data 3D layers | F | **Alternative / P2** | Useful for site-level macro context | Geospatial focus; adds weight; not required for under-debris scene |
| Yjs | CRDT sync for annotations/incident state | G | **PROPOSED primary** | JS-first, mature; matches TS frontend; LAN via local relay or direct provider | Needs a local relay process; provider choice must be verified fully offline (TO VERIFY) |
| Automerge | Alternative CRDT | G | **Alternative** | Strong history/merge semantics | Different bindings; only adopt if Yjs fails the sync spike |

Application stack already recorded in `docs/architecture/TECH_STACK_DECISIONS.md` (Python 3.13, NumPy/SciPy, FastAPI, TypeScript, Vite, pytest). **Conflict noted:** that document proposed a custom NumPy/SciPy structural solver as an option (D-002). Given the 30-point rubric line, a custom solver alone is **not recommended**; use the handbook-named engines for results, and custom closed-form calculations only as independent validation references. The stack is not changed by this PRD; D-002 should be revised by the team (§24).

---

## 15. Algorithms and Engineering Methodology

### 15.1 Signal conditioning
Per channel: remove DC, optional detrend, zero-phase bandpass (SciPy), optional wavelet threshold denoising, SNR estimate (PROPOSED definition: band-limited signal power over noise power in a noise-only segment; the handbook does not define SNR — **OPEN**).

### 15.2 GCC-PHAT
For channels *i, j* with spectra *X<sub>i</sub>(f), X<sub>j</sub>(f)*:

R<sub>ij</sub>(τ) = IFFT{ X<sub>i</sub>(f)·X<sub>j</sub>*(f) / |X<sub>i</sub>(f)·X<sub>j</sub>*(f)| },  τ̂<sub>ij</sub> = argmax R<sub>ij</sub>(τ).

PHAT whitening makes the peak sharp and robust to reverberation but amplifies noise in low-energy bins, so the band is restricted. Sub-sample peak via interpolation. Peak-to-sidelobe ratio (PSR) is the quality metric. Timing sensitivity: range error ≈ v·σ<sub>t</sub> (e.g. v = 3000 m/s with 1 ms timing error ⇒ 3 m; v is illustrative only, **not** a project parameter).

### 15.3 TDOA solve and probability cloud
Model: Δt<sub>ij</sub> = (‖r − s<sub>i</sub>‖ − ‖r − s<sub>j</sub>‖) / v. Unknowns (x, y, z), plus v if unknown; needs ≥ 4 sensors for three independent delays with known v, ≥ 5 if v is unknown, more for robustness. Method: coarse grid evaluation of the likelihood L(r, v) ∝ exp(−Σ w<sub>ij</sub>(Δt̂<sub>ij</sub> − Δt<sub>ij</sub>(r, v))² / 2σ²), marginalise v over its prior, refine the maximum with nonlinear least squares; the normalised grid is the probability cloud, its covariance the uncertainty. Heterogeneous media: piecewise velocity along the ray (straight-ray approximation first; ray bending is a limitation recorded in results). **Geometry caveat:** if all sensors lie in one plane, a source at (x, y, +z) and (x, y, −z) produce identical delays; the solve uses a below-surface constraint and flags the ambiguity.

### 15.4 Decoy and clutter rejection
Physical and statistical tests, each reported with its value and threshold: (a) harmonic-comb test for stationary engine/generator fundamentals; (b) stationarity of band power over time (a generator is steady, a trapped person's signal is intermittent — **assumption, signal type OPEN**); (c) spatial consistency (decoy localizes outside the rubble volume or with large residual); (d) coherence across channels consistent with a point source; (e) envelope/impulsiveness. Decision rule: any hard-fail test ⇒ REJECTED_AS_DECOY with the reasons. Thresholds are calibrated on development data by ROC; the cost of a false alarm is higher than a miss under HG-3, and the resulting miss rate is reported honestly.

### 15.5 Structural mechanics and keystone procedure
1. Build model from blocks, contacts, materials (degraded), supports.
2. **Baseline:** settle under gravity to equilibrium (kinetic energy below ε or timeout).
3. **Keystone sweep:** for each candidate block *b*: clone baseline, delete *b*, step until settled/collapsed, record displacement d<sub>b</sub> of remaining blocks relative to baseline.
4. **Label:** RED if d<sub>b</sub> > **0.05 m** (HB); AMBER if d<sub>b</sub> lies within a band below 0.05 m (PROPOSED width) **or** the label changes across the sensitivity ensemble (friction, density, defect knockdown ranges); GREEN otherwise.
5. Colours are outputs of this procedure only; manual colour assignment is forbidden (FR-UI-003).

"Collapse displacement" is not defined in the handbook (maximum displacement of any block? of the supported structure? centre of mass?). PROPOSED: report **max displacement of any remaining block** as primary and the mass-weighted mean as secondary; the choice must be recorded as a decision before implementation (§24).

### 15.6 Bearing capacity and Factor of Safety
Load scenario: dead load plus rescuer load P = 200 kg × g = 1962 N at the chosen location(s) (HB 200 kg). Residual bearing capacity: increase the rescuer load by factor λ until the failure criterion (displacement limit or element capacity) is reached; capacity = λ<sub>f</sub>·P. **FoS = λ<sub>f</sub>** (i.e., capacity ÷ demand on the rescuer load) — PROPOSED; for sliding/overturning mechanisms use resisting ÷ driving effects; FoS reported = minimum over mechanisms with the governing mechanism named. FoS ≥ 2.0 required post-shoring (HB). Shoring modelled as added support elements with an assumed capacity (parameter, sourced or flagged). Sensitivity ranges are reported with FoS so a single optimistic value is never the only evidence.

### 15.7 Routing
Occupancy and signed-distance field from the scene; start at entry holes, goal at the victim region (posterior-weighted). Cost = path length + w<sub>c</sub>·clearance penalty + w<sub>s</sub>·structural-risk term (RED blocks: forbidden to touch/disturb and avoided with a buffer; AMBER: penalised). Hard constraints: clearance ≥ rescuer envelope; route never requires removing a RED block. A\* on the voxel graph (P0); RRT\* with seeded sampling (P1). After planning, rescuer load is applied along the route in the stability model (FR-ROUTE-004); only then is the route labelled STRUCTURE-VERIFIED.

### 15.8 Ground truth for tests
Synthetic localization cases: place a source at known (x, y, z) in a known velocity model, simulate arrival times to sensors (analytic travel time for the declared model), convolve with a documented source waveform, add noise at the target SNR using generator/engine/water noise (partly derived from ESC-50/UrbanSound8K, partly synthetic), seeded. Structural cases: constructed assemblies with analytic answers (block on incline FoS = μ/tanθ; cantilever δ = PL³/3EI; arch/stack with a known keystone). Voids: meshes with constructed cavities and entries. **Limitation:** synthetic propagation uses our own forward model, so passing synthetic tests does not prove real-world accuracy (domain gap, §21).

---

## 16. UI/UX and Tactical Interface Requirements

Layout (PROPOSED): central 3D viewport; left layer/legend panel; right evidence/detail panel; bottom strip with waveform and force readouts; top status bar (incident, sync state, peers, not-certified notice, offline indicator).

| Panel / control | Content and operator actions |
|---|---|
| 3D viewport | Orbit, section plane, focus-on-victim, measure; layers: rubble, blocks, voids, entries, cloud, routes, shoring, defects, sensors |
| Risk legend | RED / AMBER / GREEN with shape/label redundancy; counts; "why" for any block |
| Localization panel | Verdict, confidence, ± region, evidence button, decoy test results |
| Waveform/spectrum | Live or replayed traces, picks, delays |
| Structural panel | Load scenario (200 kg default), run button, progress, displacement/force gauges, FoS vs 2.0 |
| Route/shoring panel | Candidate routes, clearance, verified/unverified, shoring pins list |
| Alerts | Prioritised list; critical alerts persist until acknowledged by an authorised role |
| Incident overview | Squad devices, sync state, task status, timeline |

Visual states: results are FRESH / STALE / RUNNING / FAILED / NOT VERIFIED; uncertain results are amber with reason; failures never display as numbers. Interaction principles: one-glance risk, no more than two actions to reach evidence for any number, large targets, dark theme, text alternative to colour. Not a CRUD pin dashboard: the primary object is the computed 3D situation, not a list of pins.

---

## 17. Offline Operation and P2P Synchronization

| Topic | Specification |
|---|---|
| Offline guarantee | No network calls at runtime; all libraries, models, fonts, tiles/assets vendored; CI-style test blocks network and fails on any attempt (FR-OFF-001) |
| Offline install | Prefetched wheels/npm cache and model weights in a hashed bundle; install procedure documented and tested on a clean machine (P0 for demo) |
| Local persistence | Embedded local store plus content-addressed files; nothing leaves the device unless exported |
| LAN sync | Yjs (PROPOSED) with a local relay on the host laptop, or direct peer provider if verified to work with no internet/signalling; Automerge only if Yjs fails the spike |
| Synced data | Incident metadata, annotations, task state, result summaries and references; heavy artifacts exchanged as hash-verified bundles |
| Conflicts | CRDT merge for annotations; analysis runs immutable and versioned — concurrent runs coexist, never merged; stale flags propagate |
| Disconnect/recovery | Local-first; queued updates merge on reconnect; status indicator shows peers, last sync, pending ops |
| Missing peers | No peers is a normal state, not an error |
| Security | LAN exposure opt-in; session token; Origin and size limits; no secrets in the CRDT document |

Yjs vs Automerge (evaluation, not both required): Yjs — mature, compact updates, strong browser ecosystem, fits our TypeScript frontend, relay provider requires a small local server; Automerge — rich document history, multi-language core, different provider story. Decision gate: a spike must show two devices converging on LAN with the internet disabled; first to pass is chosen; recorded as a decision.

---

## 18. Testing and Validation Strategy

Principles: tests assert known ground truth with tolerances and stated reasons; no assertion of non-null only; no weakening to pass; reproducible seeds; development and blind data kept separate; blind files never used for tuning. Tooling per `docs/quality/TEST_STRATEGY.md`.

### 18.1 Test families

| Family | Scope |
|---|---|
| Unit | GCC-PHAT, filters, solver, metrics, FoS, route cost, CRDT helpers |
| Integration | Module hand-offs and API schemas |
| End-to-end | Import → analyse → render → verify, in a browser, network blocked |
| Signal-processing | Known-delay pairs; closure; filter phase |
| Synthetic localization | Ground-truth (x,y,z), depth 2–8 m, SNR −5…−10 dB (and wider sweep), many seeds |
| Blind multi-sensor | Evaluation procedure, single use, logged |
| Decoy rejection | Generator decoys and clutter-only recordings; ROC |
| Noise robustness | Water, generator, engine noise types; velocity-error sensitivity |
| Defect detection | CODEBRIM-test metrics; rubble-like images separately |
| Geometry/void | Constructed cavities/entries; IoU, counts |
| Keystone removal | Constructed keystone assemblies; threshold behaviour at 5 cm |
| Solver validation | Closed-form references; mesh/time-step convergence |
| FoS and shoring | Hand calculations; post-shoring ≥ 2.0 case and a failing case that must report failure |
| Path clearance | Independent clearance computation; RED-avoidance scene |
| Offline | Airplane-Mode run; outbound-connection detector |
| LAN sync | Two/three peers, concurrent edits, partitions |
| Failure recovery | Kill during run/write; sensor drop; peer drop |
| Performance | Time and memory on the reference laptop |
| Regression | Full suite on every PR |

### 18.2 Ground-truth establishment
As §15.8. Keystone ground truth for the *blind* structural cases is **OPEN** (who defines which blocks are keystones, by which simulation?) — clarify with organisers; until then F1 is computed against our own constructed cases only and labelled as such.

### 18.3 Data policy
Development data: synthetic generators, approved public datasets with recorded licence. Blind data: stored separately, not committed, hashes logged, opened only for the final evaluation. Repository is public: no restricted data committed.

### 18.4 Metrics
Euclidean localization error (m): mean, median, p90, max over cases; false-alarm rate with decoy count; keystone precision/recall/F1 and false-GREEN count; FoS (value, mechanism, load); detector precision/recall per class; throughput; memory.

---

## 19. Evaluation Metrics and Judging Alignment

Benchmarks (HB-p39):

| Benchmark | Requirement (exact) |
|---|---|
| Air-Gapped Zero-Connectivity | Entire stack must run with Wi-Fi/internet completely disabled; Airplane Mode / local LAN only |
| Part A — 3D Through-Concrete Localization Error | Euclidean localization error (m) across **15 blind multi-sensor test cases**; **2–8 m** depth; **−5 to −10 dB** water/generator SNR; **0% false alarms** on empty-rubble generator decoys |
| Part B — Keystone and Bearing-Capacity Validation | Keystone identification **F1** (keystone = removal triggers **> 5 cm** collapse displacement); **verified FoS ≥ 2.0** after recommended shoring under **200 kg** rescuer load |

The handbook gives **no numeric pass threshold for localization error** — **OPEN** (§24). We will report the distribution and not claim "passing" against an invented number.

### 19.1 100-point rubric (exact)

| Criterion | Points |
|---|---:|
| Physics-Valid Through-Debris Life Localization (Part A) | 25 |
| 3D Void, Entry-Hole and Safe Evacuation Routing (Part B) | 20 |
| Structural Stability, Keystones and Bearing Capacity (Part B) | 30 |
| Zero-Connectivity Offline and Systems Engineering | 15 |
| Rescue Commander 3D Tactical UX (plus optional hardware) | 10 |
| **Total** | **100** |

### 19.2 Per-criterion alignment

| Criterion | What judges evaluate (HB) | Required functionality | Evidence | Demo | Metrics | Tests | Likely failures |
|---|---|---|---|---|---|---|---|
| Localization (25) | 3D TDOA/seismic accuracy under low SNR, velocity modelling, decoy rejection | FR-LOC-001..015 | EVAL_REPORT localization table; evidence panel | Blind buried-in-flood file | Error (m), credible-region coverage, false-alarm rate | T-LOC-*, T-EVAL-* | Wrong velocity, coplanar array ambiguity, decoy false alarm |
| Void/entry/routing (20) | Accurate hole/cavity extraction from 3D geometry; clearance-verified pathfinding | FR-VOID-*, FR-ROUTE-* | Clearance values, IoU of cavities | Route to victim with clearance readout | Cavity IoU/count, min clearance, route validity | T-VOID-*, T-ROUTE-* | Invented cavities, route through RED zone, clearance wrong |
| Structural (30) | Real computational mechanics (OpenSeesPy/PyBullet/Rapier3D), defect-degraded capacity, shoring safety | FR-DEF-*, FR-STR-* | Solver logs, closed-form comparisons, parameter provenance | Live RED keystone removal; 200 kg load; shoring FoS | F1, displacement, FoS | T-STR-*, T-DEF-* | Hardcoded labels, FoS < 2.0, solver not converging, unsourced degradation |
| Offline/systems (15) | 100% air-gapped execution, fast simulation throughput, clean offline squad sync | FR-OFF-*, NFR-* | Network-block test log, throughput numbers, two-device sync | Airplane Mode + sync | Time per sweep, convergence | T-OFF-* | Hidden CDN call, slow sweep, sync divergence |
| UX (10) | Unmistakable Red/Amber/Green clarity, live waveform/force readouts, field usability | FR-UI-* | Screens, readout panels | Whole demo | Time-to-comprehension heuristic (PROPOSED), accessibility checks | T-UI-* | Colour-only coding, cluttered UI |

### 19.3 EVAL_REPORT.md (mandatory deliverable)

Generated offline by FR-EVAL-001. Contents: environment (hardware, OS, versions, offline proof); datasets and hashes; method summary; per-case localization table and aggregate (mean/median/p90/max, m); decoy table and **false-alarm rate with the number of decoys**; keystone confusion matrix, precision/recall/**F1**, false-GREEN count; post-shoring **FoS** with load scenario, governing mechanism and sensitivity range; throughput and memory; failures and known limitations; reproducibility instructions. No number is written by hand.

---

## 20. Live Demonstration Plan

HB-p40: "Airplane Mode demo processing 2 blind multi-sensor files (1 buried signal in flood noise, 1 empty rubble generator decoy), plus a live removal simulation of a RED keystone slab and 200 kg rescuer load verification." The handbook states no time limit beyond "stage slot" (**duration OPEN**).

| Step | Action | Expected |
|---|---|---|
| 0 | Confirm Airplane Mode; show network indicators off | No network dependency |
| 1 | Load blind file 1 (buried signal, flood noise) | DETECTED, (x, y, z) with uncertainty and cloud |
| 2 | Load blind file 2 (generator decoy) | REJECTED_AS_DECOY with reasons; **no alarm** |
| 3 | Open rubble scene; show defects and RED/AMBER/GREEN | Labels from computation |
| 4 | Select a RED keystone slab; run live removal | Displacement shown, > 5 cm, collapse visible |
| 5 | Apply 200 kg rescuer load (1962 N) on the unshored structure | FoS displayed (may be < 2.0) |
| 6 | Show recommended shoring pins and re-verify | Post-shoring **FoS ≥ 2.0** or an honest NOT VERIFIED |
| 7 | Show route from entry hole to victim with clearance | Verified status shown |
| 8 | Show second device syncing an annotation over LAN | Converged state |
| 9 | Open EVAL_REPORT.md | Metrics generated air-gapped |

Pass criteria (HB-p40): localization across 2–8 m at −5 to −10 dB SNR; 0% false alarms on decoys; keystones from > 5 cm displacement; FoS ≥ 2.0 after shoring under 200 kg; entire workflow offline. Rehearsal and fallback (PROPOSED): pre-warmed solver caches, recorded fallback of the sequence only as a labelled replay, never presented as live.

---

## 21. Risks, Assumptions, and Limitations

### 21.1 Risk register

| ID | Risk | Likelihood | Impact | Mitigation | Residual |
|---|---|---|---|---|---|
| R-01 | Signal-propagation uncertainty (velocity unknown/heterogeneous) | High | High | Velocity prior marginalised; sensitivity reporting; show assumption | Medium |
| R-02 | Sensor calibration/placement error | Medium | High | QC, geometry quality indicator, explicit calibration fields | Medium |
| R-03 | Low SNR (−5 to −10 dB) degrades GCC-PHAT | High | High | Band-limiting, multi-pair fusion, uncertainty shown | Medium |
| R-04 | Floodwater/generator interference | High | High | Decoy tests, harmonic rejection, noise-type ablations | Medium |
| R-05 | Few real labelled seismic/acoustic datasets | High | High | Synthetic ground-truth generation; label as synthetic | High |
| R-06 | Synthetic-to-real domain gap | High | High | State limitation in report; keep forward model simple and documented | High |
| R-07 | CODEBRIM generalisation to rubble | High | Medium | Separate reporting; degradation as assumption | Medium |
| R-08 | Incomplete/inaccurate rubble geometry | Medium | High | Validation report; uncertainty flags | Medium |
| R-09 | Simplified material models | High | High | Documented, sourced, engineer-overridable; sensitivity | Medium |
| R-10 | Rigid-body simulation limits (no crushing, approximate friction) | High | Medium | State limits; closed-form validation; AMBER band | Medium |
| R-11 | Solver assumption errors / non-convergence | Medium | High | Convergence tests; explicit failure states | Low–Medium |
| R-12 | Localization uncertainty misread as precision | Medium | High | Always show region and confidence; no point-only display | Low |
| R-13 | Offline hardware limits (throughput, memory) | Medium | Medium | Early benchmark; parallel/early-stopping sweep | Medium |
| R-14 | LAN sync conflicts/partitions | Medium | Medium | CRDT; immutable runs; sync tests | Low |
| R-15 | Operator misinterpretation | Medium | High | Evidence panel, plain-language states, training notes | Medium |
| R-16 | **False confidence in structural safety** | Medium | **Critical** | Not-certified notice; NOT VERIFIED state; show assumptions and sensitivity; engineer review role | Medium |
| R-17 | Python 3.13/arm64 wheels for OpenSeesPy/PyBullet unavailable offline | Medium | High | Early spike; fallback Python version or Rapier3D; bundle wheels | Medium |
| R-18 | Time: 24-hour MVP versus breadth | High | High | Strict P0 cut line (§22) | Medium |
| R-19 | Handbook ambiguities (§24) resolved wrongly | Medium | Medium | Ask organisers; record decisions | Low |

### 21.2 Facts, assumptions, proposals, unknowns

| Category | Items |
|---|---|
| Confirmed (handbook) | All thresholds in §19, exclusions §7, stack names §14, rubric §19.1, live test §20 |
| Assumptions | A-1 source is a point source in a quasi-homogeneous or layered medium; A-2 sensor clocks synchronised to within the timing error budget; A-3 rubble blocks behave as rigid bodies for collapse; A-4 straight-ray travel paths |
| Proposed decisions | Everything labelled PROPOSED |
| Unresolved | §24 |

Limitations stated to users: not certified; rigid-body and linear-element models; straight-ray propagation; synthetic validation only; detector trained on non-rubble imagery.

---

## 22. Implementation Roadmap and Priorities

Timing context: the event runs 18–19 December 2026 and the handbook describes a **24-hour MVP**. The ordering below is dependency-driven; feasibility within the window must be judged by the team.

### 22.1 Priority definition

| Priority | Content |
|---|---|
| **P0 (mandatory MVP, HB-p39)** | FR-LOC-001..004, 006..012, 015; FR-VOID-001..007; FR-DEF-001..005; FR-STR-001..015; FR-ROUTE-001..005, 007; FR-UI-001..010; FR-OFF-001..009; FR-EVAL-001..005 |
| **P1 (important)** | FR-LOC-005, 013, 014; FR-DEF-006 and extra classes; FR-ROUTE-006, 008; RRT\*; FR-UI-011; FR-OFF-010; optional hardware |
| **P2 (future)** | Landslide4Sense/RescueNet context layers; Deck.gl macro view; ray-bending velocity models; additional solver cross-checks |

### 22.2 Dependency-aware sequence

```mermaid
flowchart LR
  S0[Spikes: PyBullet/OpenSeesPy install, Yjs LAN sync, offline bundle] --> S1
  S1[Ingest + QC + synthetic generator] --> S2[GCC-PHAT + TDOA + cloud]
  S2 --> S3[Decoy rejection]
  S0 --> B1[Scene ingest + blocks]
  B1 --> B2[Voids + entries + clearance]
  B1 --> D1[Structural model + baseline]
  D1 --> D2[Keystone sweep + labels + F1]
  DEF[Defect detector + degradation] --> D1
  D2 --> D3[FoS + shoring + verify]
  B2 --> R1[Routing + risk-aware cost]
  D2 --> R1
  S2 --> R1
  U1[UI shell + 3D scene] --> U2[Overlays, panels, readouts]
  S3 --> U2
  D3 --> U2
  R1 --> U2
  G1[Local store + sync] --> U2
  U2 --> E1[EVAL_REPORT + offline demo rehearsal]
```

Recommended order (PROPOSED): (1) spikes that can sink the plan — install/run PyBullet and OpenSeesPy offline, Yjs LAN sync, offline bundle; (2) Part A end to end; (3) scene + structural + keystone + FoS; (4) routing; (5) UI integration throughout; (6) EVAL_REPORT and rehearsal. Offline execution is verified from the first slice onward, not at the end (it is a disqualifier). Each step is delivered as a vertical slice through `/feature` per `CLAUDE.md`.

---

## 23. Acceptance Criteria and Definition of Done

**Feature DoD:** acceptance criteria met; unit/integration/e2e/negative/regression tests pass; engineering validation recorded; independent security review done; offline verified; docs updated (CODEBASE_GUIDE, TEST_REPORT, Project_Status); assumptions and limitations recorded; no hardcoded results.

**Product acceptance (HB targets, to be measured):**

| ID | Criterion | Evidence |
|---|---|---|
| AC-1 | Entire workflow runs in Airplane Mode with no network use | Network-block test log |
| AC-2 | Localization across 2–8 m at −5 to −10 dB on the blind cases; error distribution reported | EVAL_REPORT |
| AC-3 | 0% false alarms on generator decoys, with decoy count | EVAL_REPORT |
| AC-4 | Keystone labels follow the > 5 cm rule; F1 reported | EVAL_REPORT |
| AC-5 | Post-shoring FoS ≥ 2.0 under 200 kg verified by the solver | EVAL_REPORT, stored run |
| AC-6 | Void/entry extraction and clearance-verified route | Route record |
| AC-7 | Tactical UI shows cloud, RED/AMBER/GREEN, shoring pins, readouts | Demo |
| AC-8 | Two devices sync over LAN without internet | Sync test |
| AC-9 | `EVAL_REPORT.md` produced air-gapped | Generated file |

Nothing is marked achieved in this document.

---

## 24. Open Questions and Decisions Required

| # | Question / decision | Impact | Proposed handling |
|---|---|---|---|
| Q1 | Waveform file format, sample rate, channel count, sensor geometry, units, time reference for the blind files | FR-LOC-001/002 | Ask organisers; build against a documented internal format plus adapters |
| Q2 | Nature of the "buried signal" (tapping, voice, heartbeat-band micro-vibration?) and generator signal | Decoy tests, band selection | Ask; until known, the band and the stationarity test are assumptions |
| Q3 | SNR definition (bandwidth, reference) | Test design | Define ours and state it |
| Q4 | Pass threshold for localization error (m) | AC-2 | HB has none; report distribution; ask organisers |
| Q5 | Velocity/medium parameters in the blind scenarios | FR-LOC-009 | Ask; otherwise prior ranges with sensitivity |
| Q6 | Rubble scene format and whether blocks are pre-segmented | FR-VOID-001/003 | Ask; support mesh and point cloud via Trimesh/Open3D |
| Q7 | Ground truth and definition of "collapse displacement" for keystone F1 on blind cases | FR-STR-006..008 | Record decision (§15.5); ask organisers |
| Q8 | FoS definition and rescuer-load location/dynamics | FR-STR-010 | Record decision before implementation (§15.6) |
| Q9 | Structural solver choice per task; revise D-002 (custom solver) | Rubric (30 pts) | Adopt handbook-named engines; spike |
| Q10 | Wheel availability of OpenSeesPy/PyBullet on Python 3.13 arm64 | R-17 | Spike first |
| Q11 | Yjs vs Automerge and offline provider | FR-OFF-004 | Spike; pick first that passes |
| Q12 | Material parameters and degradation factors and their citations | FR-DEF-004 | TO VERIFY from engineering sources |
| Q13 | Rescuer clearance envelope | FR-ROUTE-002 | Parameter; value to be agreed with an engineer |
| Q14 | Optional hardware: which, and is it worth the time | UX score | P1; decide after P0 |
| Q15 | Dataset licences/URLs/splits (ESC-50, UrbanSound8K, Landslide4Sense, RescueNet, CODEBRIM) | Compliance | TO VERIFY before use; public repo |
| Q16 | Stage time limit | Demo | Ask |
| Q17 | Repository visibility and licence | Compliance | Team decision |

Conflicts between PRD and current repository documents (docs only; no source code exists): `ROADMAP.md` places offline packaging last (S9) although offline is a disqualifier and should be verified from the first slice; `FEATURE_BACKLOG.md` B-013 and `THREAT_MODEL.md` treat P2P sync as unscoped, but the handbook makes it mandatory; `DECISIONS.md` D-002 / `TECH_STACK_DECISIONS.md` favour a custom solver; `ARCHITECTURE.md` lists the geometry library as undecided although the handbook names Open3D/Trimesh. These documents have **not** been edited by this task.

---

## 25. Glossary

| Term | Meaning |
|---|---|
| Air-gapped | Running with no internet; Airplane Mode or local LAN only |
| TDOA | Time difference of arrival between sensors |
| GCC-PHAT | Generalised cross-correlation with phase transform |
| PSR | Peak-to-sidelobe ratio of a correlation peak |
| SNR | Signal-to-noise ratio (dB); definition OPEN |
| Geophone / piezo | Sensors measuring ground velocity / vibration-induced charge |
| Keystone | Block whose removal triggers > 5 cm collapse displacement (HB) |
| RED / AMBER / GREEN | Keystone / uncertain / candidate-safe classification |
| FoS | Factor of Safety (capacity ÷ demand), ≥ 2.0 required post-shoring |
| Shoring | Temporary supports to stabilise debris |
| Residual bearing capacity | Load the damaged structure can still carry |
| CRDT | Conflict-free replicated data type (Yjs/Automerge) |
| Decoy | Empty-rubble recording with generator noise but no living source |
| Domain gap | Difference between synthetic/training and real conditions |
| SDF | Signed distance field |
| EVAL_REPORT.md | Mandatory evaluation output |

---

## 26. Traceability Matrix

Test IDs mirror requirement IDs (T-LOC-001 tests FR-LOC-001, etc.). Metric column names the evaluation measure; "dataset" is the input class.

| Requirement | Test ID | Dataset / input | Expected result | Metric |
|---|---|---|---|---|
| FR-LOC-001 | T-LOC-001 | Valid + 8 malformed fixtures | Valid loads exactly; each fault → distinct error | Pass/fail |
| FR-LOC-002 | T-LOC-002 | Coplanar, collinear, duplicate arrays | Flags raised | Pass/fail |
| FR-LOC-003 | T-LOC-003 | Faulted recordings | QC flags match faults | Flag accuracy |
| FR-LOC-004 | T-LOC-004 | Impulse across channels | Equal delay through filter | Samples |
| FR-LOC-005 | T-LOC-005 | Dev noise sweep | Ablation result recorded | Δ median error (m) |
| FR-LOC-006 | T-LOC-006 | Known-delay pairs, SNR sweep | Delay recovered | Error (samples) vs SNR |
| FR-LOC-007 | T-LOC-007 | Injected outlier pairs | Outlier flagged | Detection rate |
| FR-LOC-008 | T-LOC-008 | Synthetic cases, 2–8 m, −5…−10 dB | Error distribution | Euclidean error (m) |
| FR-LOC-009 | T-LOC-009 | Velocity-perturbed cases | Bias table | m per % error |
| FR-LOC-010 | T-LOC-010 | Dev set | Coverage of credible regions | Coverage fraction |
| FR-LOC-011 | T-LOC-011 | Generator decoys + clutter | 0 false alarms | False-alarm rate (+ n) |
| FR-LOC-012 | T-LOC-012 | Synthetic cases | Cloud peak = estimate; sums to 1 | Tolerance |
| FR-LOC-013 | T-LOC-013 | Multi-window dev data | Fused ≤ single | Δ error |
| FR-LOC-014 | T-LOC-014 | Replayed stream | Equals file mode | Identical output |
| FR-LOC-015 | T-LOC-015 | Channel-drop cases | Status/uncertainty change | Pass/fail |
| FR-VOID-001 | T-VOID-001 | Valid/malformed scenes | Loads/rejects | Pass/fail |
| FR-VOID-002 | T-VOID-002 | Transform cases | Round-trip exact | 1e-9 m |
| FR-VOID-003 | T-VOID-003 | Constructed block scenes | Volume conserved | Relative error |
| FR-VOID-004 | T-VOID-004 | Scenes with known cavities | All found, none invented | IoU, counts |
| FR-VOID-005 | T-VOID-005 | Scenes with known entries | Entries found | Recall/precision |
| FR-VOID-006 | T-VOID-006 | Analytic geometry | Clearance within voxel | m |
| FR-VOID-007 | T-VOID-007 | Victim+scene fixtures | Correct association | Pass/fail |
| FR-DEF-001 | T-DEF-001 | CODEBRIM test split (TO VERIFY) | Metrics reported | Precision/recall per class |
| FR-DEF-002 | T-DEF-002 | Defect fixtures | Overlay links correct | Pass/fail |
| FR-DEF-003 | T-DEF-003 | Severity fixtures | Deterministic grade | Pass/fail |
| FR-DEF-004 | T-DEF-004 | Mapping table | Sourced; changes output | Pass/fail |
| FR-DEF-005 | T-DEF-005 | Defect→solver fixtures | Provenance present | Pass/fail |
| FR-DEF-006 | T-DEF-006 | Split files | No leakage | Overlap = 0 |
| FR-STR-001 | T-STR-001 | Invalid models | Validator rejects | Pass/fail |
| FR-STR-002 | T-STR-002 | Parameter files | Source tags present | Pass/fail |
| FR-STR-003 | T-STR-003 | 200 kg scenario | 1962 N | Exact |
| FR-STR-004 | T-STR-004 | Stable/unstable assemblies | Correct behaviour; reproducible | Pass/fail |
| FR-STR-005 | T-STR-005 | Cantilever, column | Closed-form match | % error |
| FR-STR-006 | T-STR-006 | Known keystone assembly | Displacement recorded | m |
| FR-STR-007 | T-STR-007 | Boundary cases around 0.05 m | Label rule exact | Pass/fail |
| FR-STR-008 | T-STR-008 | Constructed labelled set | F1 correct | F1, false-GREEN |
| FR-STR-009 | T-STR-009 | Analytic capacity cases | Within tolerance | % error |
| FR-STR-010 | T-STR-010 | Incline/arch hand calcs | FoS matches | % error |
| FR-STR-011 | T-STR-011 | Sensitivity-flip case | AMBER | Pass/fail |
| FR-STR-012 | T-STR-012 | Unsafe assembly | Shoring improves FoS or failure reported | FoS delta |
| FR-STR-013 | T-STR-013 | Shored assemblies | Pass only if ≥ 2.0 | FoS |
| FR-STR-014 | T-STR-014 | Any result | Notice + assumptions present | Pass/fail |
| FR-STR-015 | T-STR-015 | N-block sweep | Time recorded | s |
| FR-ROUTE-001 | T-ROUTE-001 | Open/blocked scenes | Path/none | Pass/fail |
| FR-ROUTE-002 | T-ROUTE-002 | Narrow-passage scene | Clearance equals independent value | m |
| FR-ROUTE-003 | T-ROUTE-003 | Scene with RED on short path | Avoids RED | Pass/fail |
| FR-ROUTE-004 | T-ROUTE-004 | Route + load | Verified only if FoS ok | Pass/fail |
| FR-ROUTE-005 | T-ROUTE-005 | Shoring scene | Pins tied to FoS effect | Pass/fail |
| FR-ROUTE-006 | T-ROUTE-006 | Uncertain victim | Alternative routes | Pass/fail |
| FR-ROUTE-007 | T-ROUTE-007 | Changed inputs | STALE then recomputed | Pass/fail |
| FR-ROUTE-008 | T-ROUTE-008 | Removal-route scene | Stepwise verification | Pass/fail |
| FR-UI-001..011 | T-UI-001..011 | Reference incident, Playwright, network blocked | Elements present and consistent with stored results | Pass/fail; checklist |
| FR-OFF-001 | T-OFF-001 | Full demo, network blocked | No outbound connection | Count = 0 |
| FR-OFF-002 | T-OFF-002 | Clean machine | Starts from bundle | Pass/fail |
| FR-OFF-003 | T-OFF-003 | Kill/restart | Data intact, hash check | Pass/fail |
| FR-OFF-004 | T-OFF-004 | Two peers | Converge | Equality of state |
| FR-OFF-005 | T-OFF-005 | Bundle with bad hash | Rejected | Pass/fail |
| FR-OFF-006 | T-OFF-006 | Concurrent edits | Deterministic merge | Pass/fail |
| FR-OFF-007 | T-OFF-007 | Partition | Converge after reconnect | Equality |
| FR-OFF-008 | T-OFF-008 | Peer join/leave | Indicator matches | Pass/fail |
| FR-OFF-009 | T-OFF-009 | Unauthenticated client | Denied | Pass/fail |
| FR-OFF-010 | T-OFF-010 | Export | Notice + provenance | Pass/fail |
| FR-EVAL-001 | T-EVAL-001 | Same inputs twice | Identical report | Diff = 0 |
| FR-EVAL-002..004 | T-EVAL-002..004 | Hand-computed cases | Metrics correct | Exact |
| FR-EVAL-005 | T-EVAL-005 | Run log | Blind hashes logged; no tuning access | Pass/fail |

---

## 27. References and Source Attribution

### 27.1 Sources

| Ref | Source | Use |
|---|---|---|
| [HB] | HackKumbh 2026 Participant Handbook, SDG-03 "Project SUB-SURFACE", pp. 38–40, read from the local PDF on 2026-12-18 | Authoritative |
| [REPO] | Existing repository documents under `docs/` and `CLAUDE.md` | Context only; may conflict (§24) |
| [PRD0.1] | Prior `prd.md` | Superseded |

Libraries, datasets and algorithms are cited by name as in [HB]. Their URLs, versions, licences, dataset sizes beyond the figures in [HB], and publication details are **TO VERIFY**; none are asserted.

### 27.2 Handbook requirement register (checklist used for the consistency audit)

| ID | Handbook item (page) | PRD location |
|---|---|---|
| HB-01 | Title, category, domain, users, SDGs 3/9/11/13 (p38) | §2–§5 |
| HB-02 | Optical/thermal/GHz radar cannot see through 5 m wet RC; use elastic/acoustic physics; air-gapped (p38) | §4, §7 |
| HB-03 | Inputs: multi-channel geophone/piezo/acoustic waveforms with propagation + flood/generator noise; optional live piezo/accelerometer (p38) | §8.1, FR-LOC-001/014 |
| HB-04 | Inputs: 3D rubble scenes; CODEBRIM 5,354 boxes (p38) | §8.2–8.3, §14.2 |
| HB-05 | Inputs: blind files (buried in flood noise; generator decoy); ESC-50, UrbanSound8K, Landslide4Sense, RescueNet (p38) | §14.1, §20 |
| HB-06 | Output: 3D TDOA/seismic triangulation with decoy rejection (p38) | FR-LOC-006..011 |
| HB-07 | Output: void, crack-degradation, stability engine (OpenSeesPy/PyBullet/Rapier3D), RED/GREEN, residual capacity, FoS (p38) | §8.4, FR-STR-* |
| HB-08 | Output: entry-hole-to-victim extraction and shoring routing (p38) | §8.5, FR-ROUTE-* |
| HB-09 | Output: offline tactical 3D UI with probability clouds, red/green overlays, shoring pins, P2P LAN sync (p38) | §8.6–8.7, §16–17 |
| HB-10 | Output: EVAL_REPORT.md (loc error, false-alarm rate, keystone F1, post-shoring FoS), air-gapped (p38) | §19.3, FR-EVAL |
| HB-11 | Expected outcome: Airplane Mode; 2–8 m; −5 to −10 dB; 0% false alarms; > 5 cm keystone; FoS ≥ 2.0; 200 kg (p38) | §2, §19, §23 |
| HB-12 | Scope Part A incl. optional live input (p39) | §6.1, §8.1 |
| HB-13 | Scope Part B incl. defect classification to downgrade strength (p39) | §6.1, §8.3–8.5 |
| HB-14 | Scope Air-Gapped Field Rescue OS (Yjs/Automerge over LAN) (p39) | §6.1, §17 |
| HB-15 | Exclusions: radar-heartbeat claim; nonlinear 3D continuum FEM of rebar across city block; cloud LLM APIs; map-pin CRUD (p39) | §7 |
| HB-16 | Datasets/stack: ObsPy, SciPy (GCC-PHAT, bandpass/wavelet), ESC-50, UrbanSound8K, Landslide4Sense, RescueNet (p39) | §14.1 |
| HB-17 | CODEBRIM classes (cracks, spallation, efflorescence, exposed rebar, corrosion stains) (p39) | §14.2 |
| HB-18 | OpenSeesPy, PyBullet/Rapier3D, Open3D/Trimesh, A\*/RRT\*, Three.js/Deck.gl, Yjs/Automerge (p39) | §14.3 |
| HB-19 | Benchmark: air-gapped Wi-Fi/internet disabled (p39) | §19, FR-OFF-001 |
| HB-20 | Benchmark Part A: Euclidean error, 15 blind cases, 2–8 m, −5 to −10 dB, 0% false alarms (p39) | §19, FR-EVAL-002/003 |
| HB-21 | Benchmark Part B: keystone F1 (> 5 cm); FoS ≥ 2.0 after shoring; 200 kg (p39) | §19, FR-STR |
| HB-22 | Disqualifiers: network dependency; invalid modality; false alarm on decoy; FoS < 2.0 after shoring (p39) | §7 (HG-1..4) |
| HB-23 | Live stage test: 2 blind files, RED keystone slab removal, 200 kg verification (p40) | §20 |
| HB-24 | Timebox: stage slot (Airplane Mode) (p40) | §20 (duration OPEN) |
| HB-25 | Pass/fail criteria (p40) | §20, §23 |
| HB-26 | Rubric 25/20/30/15/10 = 100 and judged aspects (p40) | §19.1–19.2 |
| HB-27 | Rubric language: velocity modelling; clearance-verified pathfinding; defect-degraded capacity; shoring safety; fast simulation throughput; clean offline sync; Red/Amber/Green clarity; live waveform/force readouts (p40) | FR-LOC-009, FR-ROUTE-002, FR-DEF-004, FR-STR-012/015, FR-OFF-007, FR-STR-011, FR-UI-003/006 |
