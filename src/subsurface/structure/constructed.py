"""Constructed scenes for tests and the route trade-off validation (ITERATION_015).

These are builders only: they are NOT generator cases, are not reachable through the API, and make no claim about real
rubble. They exist so that a trade-off (a short tight passage against a longer wide one) can be checked against known
geometry.
"""

from __future__ import annotations

import numpy as np

from .scene import Element, Scene, box_vertices


def _box(eid: str, centre, size) -> Element:
    return Element.build(eid, "block", "concrete", box_vertices(centre, size))


def _walls(prefix: str, y0: float, y1: float, half_width: float, height: float, outer: float = 1.5) -> list[Element]:
    """Left and right wall of one segment: free between +-half_width, solid out to +-outer, ground at z = 0."""
    t = outer - half_width
    yc, ln = (y0 + y1) / 2, y1 - y0
    return [
        _box(f"{prefix}L", (-(half_width + t / 2), yc, height / 2), (t, ln, height)),
        _box(f"{prefix}R", (half_width + t / 2, yc, height / 2), (t, ln, height)),
    ]


def two_passages(height: float = 1.2, tight_width: float = 0.6, wide_width: float = 1.6) -> Scene:
    """A 2 m wide chamber with the victim at its centre and two ways out, both along y:

    north: 3 m long and ``tight_width`` wide (short, narrow, cannot be backed out with a casualty);
    south: 16 m long and ``wide_width`` wide (long, roomy). Both are ``height`` high (crawl height at the default).
    By construction the short passage is the quicker one and the long passage has the lower estimated risk."""
    els = (
        _walls("segS", -17.0, -1.0, wide_width / 2, height)
        + _walls("segC", -1.0, 1.0, 1.0, height)
        + _walls("segN", 1.0, 4.0, tight_width / 2, height)
        + [_box("roof", (0.0, -6.5, height + 0.2), (3.0, 21.0, 0.4))]
    )
    sc = Scene("two_passages", 0.0, els)
    sc.cavity = ((-1.0, -17.0, 0.0), (1.0, 4.0, height))
    sc.victim_m = (0.0, 0.0, 0.05)
    return sc


def random_corridor(seed: int) -> Scene:
    """A roofed corridor along y with seeded width, height and length (widths and heights in 0.1 m steps)."""
    rng = np.random.default_rng(seed)
    width = round(float(rng.uniform(0.7, 2.0)), 1)
    height = round(float(rng.uniform(0.7, 2.0)), 1)
    length = round(float(rng.uniform(3.0, 10.0)), 1)
    hw = width / 2
    els = [
        _box("wL", (-hw - 0.25, 0, height / 2), (0.5, length, height)),
        _box("wR", (hw + 0.25, 0, height / 2), (0.5, length, height)),
        _box("roof", (0, 0, height + 0.2), (width + 1.5, length, 0.4)),
    ]
    sc = Scene(f"corridor_{seed}", 0.0, els)
    sc.cavity = ((-hw, -length / 2, 0.0), (hw, length / 2, height))
    sc.victim_m = (0.0, 0.0, 0.05)
    return sc
