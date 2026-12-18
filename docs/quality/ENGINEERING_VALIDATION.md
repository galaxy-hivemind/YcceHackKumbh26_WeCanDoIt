# Engineering Validation

Purpose: show that physics and signal results are right for documented reasons, not just plausible. Simulated results are decision support, not certified structural assessments.

No module is implemented, so there are no results here. Required for each module before it is COMPLETED:

| Module | Independent reference (examples) | Record |
|---|---|---|
| Delay estimation / TDOA | Synthetic signals with exact known delay; closed-form geometry of source and sensors; sweep SNR −10…+10 dB with many seeds | error distribution, failure rate |
| Decoy rejection | Specified generator decoy files; empty-rubble recordings; target is 0 false alarms | confusion matrix on dev set, then once on eval set |
| Structural / FoS | Hand calculation (block on incline: FoS = μ/tanθ; cantilever deflection δ = PL³/3EI; column buckling); mesh/step convergence study | analytical vs simulated, % error |
| Keystone test | Constructed arch/stack where the keystone is known | blocks flagged vs ground truth, displacement vs 5 cm threshold |
| Shoring | Re-run FoS after shoring with 200 kg load; sensitivity to friction and density | FoS range, not a single number |

Each validation entry states: assumptions, units, parameter sources, tolerance and why, result, and limitations (what was not validated). Parameters whose values are unknown must be sensitivity-tested, not guessed silently.
