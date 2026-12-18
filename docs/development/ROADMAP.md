# Roadmap

Each step is an independently demonstrable vertical slice (see `CLAUDE.md`). Order is a proposal; adjust after team review. Dates are not committed because the hackathon schedule was not provided.

| # | Slice | Outcome visible to a user | Depends on |
|---|---|---|---|
| M0 | Dev environment (this branch) | Workflow + docs usable by both developers | — |
| S1 | **Victim localization from synthetic multi-channel waveforms** | Load/generate waveforms, see a 3D victim marker with uncertainty, tested against known ground truth at several SNRs | M0 |
| S2 | Decoy rejection (generator) | Generator signal flagged as non-victim, zero false alarms on the decoy test set | S1 |
| S3 | Rubble model viewer + block segmentation | Load a 3D model, see blocks in the 3D UI | M0 |
| S4 | Structural stability + FoS (physics spike decides engine) | Simulate a block configuration, see displacement and FoS | S3 |
| S5 | Keystone detection (RED / GREEN) | Removal test highlights blocks with > 5 cm displacement | S4 |
| S6 | Defect detection | Cracks, spalling, exposed rebar overlaid on model | S3 |
| S7 | Entry/cavity detection and extraction routes | Route drawn through safe voids | S3, S5 |
| S8 | Shoring recommendation and post-shoring FoS ≥ 2.0 check under 200 kg | Recommended shoring with re-run FoS | S4, S5 |
| S9 | Offline packaging and demo hardening | One documented offline install + demo script | all |

Open question: peer-to-peer synchronization scope (mentioned in the threat-model brief, not in the requirements given). Clarify before scheduling.
