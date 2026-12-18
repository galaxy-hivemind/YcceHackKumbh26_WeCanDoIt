# Part B plan: structural assessment, removal ranking and safe routes

Status: PLAN (2026-12-18). Nothing here is implemented. Each step below is a draft in `docs/prompts/drafts/`; implementation of a step starts only after the developer types the exact `APPROVE ITERATION_NNN`. All time estimates are rough guesses. All performance numbers will be **targets until measured**, and every measurement will be on **simulated rubble**, because no real labelled rubble data is available to us.

## Goal (user's words, condensed)
Find the **keystone** pieces a rescuer must avoid; rank the rubble pieces by **how safe they are to remove now**; rank the **routes** to the victim; accept **soldier inputs** (photos, material, edges, tilt, cracks, wall displacement, debris pattern, beam displacement), many of them **inferred from pictures with a confidence and editable**; demo a **drone shot** of a cavity (no hardware: recorded or synthetic images) and the app choosing safe routes; add **more stability factors** and **USPs**; and correct the real-life limitations.

## Findings that shape the design
| Finding | Consequence |
|---|---|
| No dataset labels keystones; CODEBRIM (bridge defects: cracks, spalling, exposed rebar, corrosion, efflorescence) is the named image data | The CNN does **perception** only (defect and material features with confidence). Keystone and safety come from a **mechanics engine**, not from the CNN. |
| Installed in the project venv: `openseespy`, `trimesh`, `pywt`, `scipy`, `numpy`. Not installed: `torch`, `pybullet`, `networkx`, any image library (PIL/cv2) | Rubble blocks: our own **rigid-block limit-equilibrium solver** (SciPy linear programming). Beams, slabs, props: **OpenSeesPy**. Route search: hand-written A*. **CNN training needs `torch` and an image reader: installing them needs the developers' permission** (CLAUDE.md). |
| `data/raw/codebrim/CODEBRIM_original_images.zip` failed its checksum (incomplete download) | Re-download needs a decision (about 5 GB). The CNN is first trained on **synthetic rubble renders we generate**, so the pipeline works without it. |
| The browser can decode photos | Inference can receive already-decoded pixel arrays from the page, so the server needs no image library for use (only for training). |
| Part A already gives the victim position with a depth uncertainty | Routes target that position; the plan uses the 90% region as the destination zone. |

## Steps (iteration drafts)
Each is a full vertical slice (input, validation, processing, API, UI, tests, docs, offline demo).

| Iteration | Plan step | Delivers | Priority | Est. |
|---|---|---|---|---|
| 007 | B0 + B1 | Scene model, synthetic rubble generator with known truth, **editable feature sheet** with source tags, confidence, range and consistency checks | Must | 6 h |
| 008 | B3 + B4 | **Stability engine** (rigid-block limit equilibrium, damage-degraded capacity, Monte Carlo ranges), **keystone map**, **removal ranking** with reasons and a **what-if** removal | Must | 9 h |
| 009 | B5 | **Cavity map** and **route ranking** (A*, clearance, structural exposure, retreat check, victim-aware) | Must | 5 h |
| 010 | B2 | **CNN perception** feeding the feature sheet with calibrated confidence, image-quality gate | Should | 5 h |
| 011 | B6 | **Shoring and Factor of Safety** with a 200 kg rescuer load (OpenSeesPy) | Should | 4 h |
| 012 | B7 + B8 | **Re-assessment loop** after each removal, **sentinel mode** (simulated vibration/tilt stream, growth-rate alert) | Could | 5 h |
| 013 | B9 | **Tactical UI** (red/amber/green), fast mode, demo script, `EVAL_REPORT.md` with Part B figures | Must | 4 h |

Cut line if time is short: Must first (007, 008, 009, 013), then 010 and 011, then 012. Total about 38 h.

## USPs and limitations: where each is handled
| Item | Handled in |
|---|---|
| Editable, explainable inputs with AI / manual / edited provenance | 007 |
| Stressed-user entry errors: range and consistency checks | 007 |
| Unknown material strength and chaotic rubble: Monte Carlo ranges, not one number | 008 |
| Hidden internal damage: "surface-only" caveat, conservative default | 007, 008 |
| What-if before you lift | 008 |
| Victim-aware ranking (Part A position and its uncertainty) | 008, 009 |
| Uncertainty-aware ranking: low confidence pushes toward the safer option, shown openly | 008, 009, 010 |
| Drone demo without hardware: staged/synthetic images, labelled as such | 009, 010 |
| CNN domain gap (bridges, not rubble) and calibration | 010 |
| Dust, dark, blur: image-quality gate | 010 |
| Factor of Safety target and shoring | 011 |
| Moving one piece changes everything: re-assessment loop | 012 |
| One tool for victim and structure: sentinel mode (simulated stream) | 012 |
| Time pressure: fast mode | 013 |
| Liability: "lower risk" never "safe", decision log | 007 to 013 |

## Extra stability factors (from USAR field guides and engineering reasoning)
Sources found: US Army Corps of Engineers US&R field and shoring guides; Fire Engineering on structural collapse (secondary sources, not the INSARAG text). Factors included in the feature sheet and engine: void type (pancake, lean-to, V, cantilever); connection state (slab-to-wall, beam seats); load carried and path redundancy; soft-storey or column damage; reinforcement and corrosion; spalling; debris loading; water or rain weight; fire or heat; foundation and ground state; expected aftershock or wind; equipment vibration; and **rate of change** of cracks, tilt and displacement. Which of these the engine uses numerically is defined per iteration; the rest are recorded and shown as context.

## Honest limits (cannot be fixed by this plan)
- All accuracy is on simulated rubble. Real collapses are untested.
- The keystone "ground truth" comes from construction (arches, lintels, stacked beams with a designated keystone) and analytic cases, not from real collapses. Our engine and the generator share assumptions, so F1 scores are a best case.
- The CNN will not have seen collapsed buildings; on real photos it will be less reliable than on our test data.
- Capacity-reduction factors for damage are **engineering assumptions** until a civil engineer reviews them.
- The cavity map comes from the staged scene (and a synthetic depth buffer for demo images); building a 3-D map from ordinary photos is **not** claimed.

## Open decisions (also listed in each draft)
1. Permission to install `torch` and an image library (training only), and whether to re-download CODEBRIM.
2. Whether to accept our own rigid-block solver instead of PyBullet (default: yes).
3. Split of work between the two developers (default: Developer A continues Part A integration and 007/008; Developer B takes 009/010; to be confirmed).
