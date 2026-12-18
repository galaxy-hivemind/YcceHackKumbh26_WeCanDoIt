"""One list of limitations, shown in the UI and printed in EVAL_REPORT.md (ITERATION_013).

Single source on purpose: the screen and the report cannot drift apart. Plain statements, no marketing.
"""

from __future__ import annotations

DECISION_SUPPORT = (
    "Decision-support estimate from a prototype. Not a certified safety assessment, not an engineering approval. "
    "Results come from simulated or entered rubble, never from a real site."
)

LIMITATIONS: list[dict[str, str]] = [
    {
        "id": "simulated",
        "title": "Simulated data only",
        "text": "Every result comes from simulated scenes (our own generator) or scenes someone typed in. No real "
        "collapse, real through-rubble recording or real site was used.",
    },
    {
        "id": "hidden_damage",
        "title": "Hidden damage cannot be seen",
        "text": "The feature sheet describes surface features only. Cracks inside, corroded steel, wet or "
        "loosened mortar and weakened connections are invisible to it.",
    },
    {
        "id": "domain_gap",
        "title": "Domain gap",
        "text": "Perception models trained on photographs of undamaged or lab-damaged structures may not transfer "
        "to real rubble; the sheet marks AI values as suggestions with a confidence.",
    },
    {
        "id": "unreviewed_factors",
        "title": "Unreviewed capacity and damage factors",
        "text": "Material strengths, damage multipliers, prop capacity, friction range and the rescuer and "
        "aftershock loads are developer assumptions. No civil engineer has reviewed them.",
    },
    {
        "id": "beam_only",
        "title": "Beam only",
        "text": "The Factor of Safety checks one beam or slab strip. Wall stability, connections, the ground, "
        "dynamics and load from further up are not checked.",
    },
    {
        "id": "rigid_blocks",
        "title": "Rigid blocks, static analysis",
        "text": "Keystones come from a static rigid-block model with dry friction, no cohesion or tension, no "
        "dynamics. Real rubble moves, settles and shifts after the first removal.",
    },
    {
        "id": "routes_assumed",
        "title": "Routes use assumed clearances",
        "text": "Route width, height and the exposure margin are assumed, not taken from a rescue protocol. A "
        "route is 'lower risk' compared with the others, never 'safe'.",
    },
    {
        "id": "photo_model",
        "title": "The photo model is weak on real photos",
        "text": "On held-out concrete-bridge photos it is right about 3 in 4 times when it reports spalling, rebar or "
        "corrosion, misses some, and detects no cracks. It is not validated on collapsed buildings. A missed defect is "
        "not evidence of none, and material is never filled from a photo.",
    },
    {
        "id": "shared_physics",
        "title": "Generator and solver share simplifications",
        "text": "The test scenes and the analysis use the same rigid-block ideas, so agreement with the "
        "designated truth is a best case, not field performance.",
    },
]
