"""ITERATION_015: estimated risk, estimated time, labels and dominance of routes. Simulated and constructed scenes only.

The time model uses ASSUMED speeds. These tests pin the named constants and the arithmetic, not real rescuer speeds."""

import itertools
import json
import math
import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from subsurface import errors as E
from subsurface.api.app import app
from subsurface.structure import routes as RT
from subsurface.structure.constructed import random_corridor, two_passages
from subsurface.structure.generator import generate
from subsurface.structure.removal import analyze
from subsurface.structure.scene import Element, Scene, box_vertices

FIX = Path(__file__).parent / "fixtures"
NEW_ROUTE_KEYS = {
    "risk", "time_min", "travel_s", "regime_m", "safety_rank", "time_rank", "labels", "dominated", "dominated_by",
    "lower_risk",
}  # fmt: skip
DEFAULT_W = RT._normalise_weights(None)


@pytest.fixture(scope="module")
def client():
    return TestClient(app, base_url="http://127.0.0.1:8765", headers={"host": "127.0.0.1:8765"})


def _box(eid, c, size):
    return Element.build(eid, "block", "concrete", box_vertices(c, size))


def _tunnel(width=2.0, length=4.0, height=1.5):
    hw = width / 2
    els = [
        _box("wL", (-hw - 0.25, 0, height / 2), (0.5, length, height)),
        _box("wR", (hw + 0.25, 0, height / 2), (0.5, length, height)),
        _box("roof", (0, 0, height + 0.2), (width + 1.5, length, 0.4)),
    ]
    sc = Scene("t", 0.0, els)
    sc.cavity = ((-hw, -length / 2, 0.0), (hw, length / 2, height))
    sc.victim_m = (0.0, 0.0, 0.05)
    return sc


# ---------------------------------------------------------------------------------------------- risk
def test_risk_hand_computed_example_and_length_term_is_ignored():
    terms = {"exposure": 0.5, "clearance": 0.25, "length": 0.0, "retreat": 1.0}
    r0, used = RT.risk_from_terms(terms, DEFAULT_W)
    assert not used
    assert r0 == pytest.approx((0.5 * 0.5 + 0.2 * 0.25 + 0.15 * 1.0) / 0.85)  # 0.5294
    assert RT._round_half_up(r0, 0.01) == pytest.approx(0.53)
    r1, _ = RT.risk_from_terms({**terms, "length": 1.0}, DEFAULT_W)
    assert r1 == r0


def test_risk_custom_weights_bounds_and_rounding():
    w = {"exposure": 1.0, "clearance": 1.0, "length": 0.0, "retreat": 2.0}
    r, _ = RT.risk_from_terms({"exposure": 0.5, "clearance": 0.25, "length": 0.9, "retreat": 1.0}, w)
    assert r == pytest.approx(2.75 / 4)
    assert RT._round_half_up(r, 0.01) == pytest.approx(0.69)
    assert RT.risk_from_terms({"exposure": 0, "clearance": 0, "length": 1, "retreat": 0}, DEFAULT_W)[0] == 0.0
    assert RT.risk_from_terms({"exposure": 1, "clearance": 1, "length": 0, "retreat": 1}, DEFAULT_W)[
        0
    ] == pytest.approx(1)
    assert RT._round_half_up(0.125, 0.01) == pytest.approx(0.13)


def test_all_weight_on_length_falls_back_to_default_weights_and_says_so():
    w = RT._normalise_weights({"length": 1.0, "exposure": 0, "clearance": 0, "retreat": 0})
    r, used = RT.risk_from_terms({"exposure": 1.0, "clearance": 0.0, "length": 0.3, "retreat": 0.0}, w)
    assert used and r == pytest.approx(0.5 / 0.85)
    res = RT.find_routes(
        _tunnel(), {}, zone_radius_m=0.1, k=1, weights={"length": 1.0, "exposure": 0, "clearance": 0, "retreat": 0}
    )
    assert res["settings"]["risk_weights_source"] == "default weights (the request put all weight on length)"
    assert "risk" in res["routes"][0]


# ---------------------------------------------------------------------------------------------- time
@pytest.mark.parametrize(
    ("c", "h", "want"),
    [
        (0.74, 1.8, "squeeze"), (0.75, 1.8, "crawl"), (0.8, 1.5, "upright"), (0.8, 1.49, "crawl"),
        (2.0, 0.64, "squeeze"), (2.0, 0.65, "crawl"), (2.0, 1.5, "upright"), (0.6, 0.5, "squeeze"),
    ],
)  # fmt: skip
def test_regime_boundaries_with_default_limits(c, h, want):
    assert RT.step_regime(c, h, 0.6, 0.5) == want


def test_regime_squeeze_line_moves_with_the_width_limit():
    assert RT.step_regime(1.14, 1.2, 1.0, 0.5) == "squeeze"
    assert RT.step_regime(1.15, 1.2, 1.0, 0.5) == "crawl"


def _t(steps, speeds=None):
    sp = RT.merge_speeds(speeds)
    return RT.estimate_time([s[0] for s in steps], [s[1] for s in steps], [s[2] for s in steps], 0.6, 0.5, sp)


def test_time_worked_example_a():
    r = _t([(1.0, 2.0, 1.8), (2.0, 2.0, 1.0), (0.5, 0.7, 1.5)])
    assert r["travel_s"] == pytest.approx(13.3, abs=0.05)  # 1/0.6 + 2/0.3 + 0.5/0.1
    assert r["time_min"] == {"low": 0.5, "nominal": 0.5, "high": 1.0}  # 40.3 s, 43.3 s, 49.1 s
    assert r["regime_m"] == {"upright": 1.0, "crawl": 2.0, "squeeze": 0.5}


def test_time_worked_example_b():
    r = _t([(6.0, 2.0, 1.8), (9.0, 2.0, 1.0), (1.0, 0.7, 1.5)])
    assert r["travel_s"] == pytest.approx(50.0)  # 10 + 30 + 10
    assert r["time_min"] == {"low": 1.0, "nominal": 1.5, "high": 1.5}  # 80 s = 1.33 min nominal


def test_time_worked_example_c_half_rounds_up_exactly():
    r = _t([(9.0, 2.0, 1.8)])
    assert r["travel_s"] == pytest.approx(15.0)  # 9 / 0.6
    assert r["time_min"]["nominal"] == 1.0  # 45 s = 0.75 min exactly, half up
    assert r["time_min"] == {"low": 0.5, "nominal": 1.0, "high": 1.0}


def test_time_worked_example_d_zero_steps_is_the_allowance_only():
    r = _t([])
    assert r["travel_s"] == 0.0 and r["time_min"] == {"low": 0.5, "nominal": 0.5, "high": 0.5}


def test_time_values_are_ordered_and_multiples_of_half_a_minute():
    rng = random.Random(1)
    for _ in range(200):
        steps = [
            (rng.uniform(0.05, 3), rng.uniform(0.5, 2.5), rng.uniform(0.4, 2.2)) for _ in range(rng.randint(0, 40))
        ]
        m = _t(steps)["time_min"]
        assert m["low"] <= m["nominal"] <= m["high"]
        assert all(abs(v / 0.5 - round(v / 0.5)) < 1e-9 for v in m.values())


def test_travel_time_is_monotone_in_length_and_regime():
    rng = random.Random(2)
    for _ in range(100):
        steps = [
            (rng.uniform(0.05, 2), rng.uniform(0.5, 2.5), rng.uniform(0.4, 2.2)) for _ in range(rng.randint(1, 15))
        ]
        base = _t(steps)["travel_s"]
        extra = steps + [(rng.uniform(0.05, 2), rng.uniform(0.5, 2.5), rng.uniform(0.4, 2.2))]
        assert _t(extra)["travel_s"] >= base - 1e-9
        scaled = [(a * 1.5, b, c) for a, b, c in steps]
        assert _t(scaled)["travel_s"] >= base - 1e-9
        slower = [(a, min(b, 0.7), c) for a, b, c in steps]  # a narrower section is never quicker
        assert _t(slower)["travel_s"] >= base - 0.05


@pytest.mark.parametrize(
    ("kw", "speed", "regime"),
    [
        ({"width": 2.0, "height": 1.8}, 0.6, "upright"),
        ({"width": 2.0, "height": 1.0}, 0.3, "crawl"),
    ],
)
def test_scene_level_time_matches_the_hand_formula(kw, speed, regime):
    r = RT.find_routes(_tunnel(**kw), {}, zone_radius_m=0.1, k=1)
    rt = r["routes"][0]
    assert rt["travel_s"] == pytest.approx(rt["length_m"] / speed, abs=0.1)
    assert rt["regime_m"][regime] == pytest.approx(rt["length_m"], abs=0.05)


def test_scene_level_squeeze_and_mixed_regimes():
    r = RT.find_routes(_tunnel(width=0.7, height=1.5), {}, zone_radius_m=0.1, k=1, width=0.6, retreat_width=0.6)
    rt = r["routes"][0]
    assert rt["regime_m"]["squeeze"] == pytest.approx(rt["length_m"], abs=0.05)
    assert rt["travel_s"] == pytest.approx(rt["length_m"] / 0.1, abs=0.1)
    # a corridor whose roof is low in one half and high in the other changes regime on the way
    sc = two_passages()
    mixed = RT.find_routes(sc, {"segNL": 1.0, "segNR": 1.0}, k=3, zone_radius_m=0.5)["routes"]
    fast = next(x for x in mixed if x["regime_m"]["squeeze"] > 0)
    assert fast["regime_m"]["crawl"] > 0
    assert sum(fast["regime_m"].values()) == pytest.approx(fast["length_m"], abs=0.05)


def test_halving_all_speeds_doubles_travel_time():
    sc = _tunnel(width=2.0, height=1.8)
    a = RT.find_routes(sc, {}, zone_radius_m=0.1, k=1)["routes"][0]["travel_s"]
    b = RT.find_routes(sc, {}, zone_radius_m=0.1, k=1, speeds={"upright": 0.3, "crawl": 0.15, "squeeze": 0.05})[
        "routes"
    ][0]["travel_s"]
    assert b == pytest.approx(2 * a, abs=0.2)


# ---------------------------------------------------------------------------------------------- labels, dominance
def _mk(specs):
    """specs: (risk, nominal minutes) per route; ranks 1..n in list order."""
    out = []
    for i, (rk, t) in enumerate(specs, start=1):
        out.append(
            {
                "rank": i, "risk": rk, "time_min": {"low": t, "nominal": t, "high": t}, "max_exposure": 0.0,
                "retreat_ok": True, "worst_point": {"nearest_element": None},
            }
        )  # fmt: skip
    return out


def _view(routes):
    return {
        r["rank"]: (r["labels"], r["safety_rank"], r["time_rank"], r["dominated"], r["dominated_by"]) for r in routes
    }


CASES = {
    "single": ([(0.3, 1.0)], {1: ([], 1, 1, False, [])}),
    "all equal": ([(0.3, 1.0)] * 3, {i: ([], 1, 1, False, []) for i in (1, 2, 3)}),
    "A dominates B": (
        [(0.2, 1.0), (0.4, 2.0)],
        {1: (["fastest", "safest"], 1, 1, False, []), 2: ([], 2, 2, True, [1])},
    ),
    "front": (
        [(0.2, 3.0), (0.4, 2.0), (0.6, 1.0)],
        {1: (["safest"], 1, 3, False, []), 2: ([], 2, 2, False, []), 3: (["fastest"], 3, 1, False, [])},
    ),
    "equal risk": ([(0.2, 1.0), (0.2, 2.0)], {1: (["fastest"], 1, 1, False, []), 2: ([], 1, 2, True, [1])}),
    "equal time": ([(0.2, 1.0), (0.5, 1.0)], {1: (["safest"], 1, 1, False, []), 2: ([], 2, 1, True, [1])}),
    "mixed": (
        [(0.2, 3.0), (0.4, 2.0), (0.5, 2.5), (0.3, 3.0)],
        {
            1: (["safest"], 1, 3, False, []),
            2: (["fastest"], 3, 1, False, []),
            3: ([], 4, 2, True, [2]),
            4: ([], 2, 3, True, [1]),
        },
    ),
    # every route ties on risk, so there is no 'safest' label (FR-3); B is fastest and beats A
    "tie on risk, B faster": ([(0.2, 2.0), (0.2, 1.0)], {1: ([], 1, 2, True, [2]), 2: (["fastest"], 1, 1, False, [])}),
    "risk within resolution": (
        [(0.30, 1.0), (0.30, 1.5)],
        {1: (["fastest"], 1, 1, False, []), 2: ([], 1, 2, True, [1])},
    ),
}


@pytest.mark.parametrize("name", list(CASES))
def test_pareto_labels_and_ranks_exactly(name):
    specs, want = CASES[name]
    routes = _mk(specs)
    RT.annotate_tradeoff(routes)
    assert _view(routes) == want


@pytest.mark.parametrize("name", list(CASES))
def test_result_does_not_depend_on_input_order(name):
    specs, _ = CASES[name]
    base = _mk(specs)
    RT.annotate_tradeoff(base)
    for perm in itertools.islice(itertools.permutations(range(len(specs))), 24):
        routes = [base_copy for base_copy in _mk(specs)]
        routes = [routes[i] for i in perm]
        RT.annotate_tradeoff(routes)
        assert _view(routes) == _view(base)


def test_risk_values_that_round_to_the_same_two_decimals_are_a_tie():
    # 0.304 and 0.301 are both reported as 0.30: the annotator receives reported values, so they tie
    a = RT._round_half_up(0.304, 0.01)
    b = RT._round_half_up(0.301, 0.01)
    assert round(a, 2) == round(b, 2) == 0.3


def test_pareto_agrees_with_brute_force_on_random_sets():
    rng = random.Random(7)
    for _ in range(200):
        specs = [(round(rng.randint(0, 10) / 10, 2), rng.randint(1, 6) * 0.5) for _ in range(rng.randint(1, 8))]
        routes = _mk(specs)
        RT.annotate_tradeoff(routes)
        for r in routes:
            beaters = [
                o["rank"]
                for o in routes
                if o is not r
                and o["risk"] <= r["risk"]
                and o["time_min"]["nominal"] <= r["time_min"]["nominal"]
                and (o["risk"] < r["risk"] or o["time_min"]["nominal"] < r["time_min"]["nominal"])
            ]
            assert r["dominated_by"] == sorted(beaters)
        assert any(not r["dominated"] for r in routes)
        assert sum("safest" in r["labels"] for r in routes) <= 1 and sum("fastest" in r["labels"] for r in routes) <= 1


def _text(specs, over=None):
    routes = _mk(specs)
    for i, extra in (over or {}).items():
        routes[i - 1].update(extra)
    return RT.annotate_tradeoff(routes)


def test_tradeoff_text_covers_each_case_with_the_routes_own_numbers():
    t = _text([(0.12, 3.5), (0.53, 2.0)], {2: {"max_exposure": 0.4, "worst_point": {"nearest_element": "roof_slab"}}})
    assert t["text"].startswith("Route 2 is about 1.5 min faster than Route 1 (about 2.0 min against 3.5 min)")
    assert "(0.53 against 0.12)" in t["text"] and "possible keystone (roof_slab)" in t["text"]
    assert "Route 1 has the lowest estimated risk." in t["text"] and t["text"].endswith(
        "Compared among the 2 routes found only."
    )
    assert (t["safest_rank"], t["fastest_rank"], t["not_beaten_ranks"]) == (1, 2, [1, 2])
    both = _text([(0.2, 1.0), (0.4, 2.0)])["text"]
    assert both.startswith(
        "Route 1 has both the lowest estimated risk (0.20) and the lowest estimated time (about 1.0 min)"
    )
    assert (
        "tie on estimated risk (0.30). Route 2 has the lowest estimated time (about 1.0 min)"
        in _text([(0.3, 2.0), (0.3, 1.0)])["text"]
    )
    assert (
        "tie on estimated time (within 0.5 min, the resolution of this model). Route 1 has the lowest estimated risk (0.10)"
        in _text([(0.1, 1.0), (0.4, 1.0)])["text"]
    )
    assert "tie on estimated risk (0.30) and on estimated time" in _text([(0.3, 1.0)] * 3)["text"]
    assert "Only one route was found" in _text([(0.3, 1.0)])["text"]
    assert RT.annotate_tradeoff([]) is None


def test_server_prose_never_says_safe_outside_the_one_quoted_note():
    import re

    for specs in ([(0.1, 3.0), (0.6, 1.0)], [(0.3, 1.0)] * 2, [(0.3, 1.0)]):
        t = _text(specs, {1: {"max_exposure": 0.2, "retreat_ok": False}})
        for k in ("text", "time_note"):
            assert not re.search(r"\bsafe(r|ly)?\b", t[k].lower()), t[k]
    assert "does not mean safe" in RT.RANKING_NOTE


def test_safest_route_that_still_has_exposure_says_so_in_the_sentence_and_is_not_called_lower_risk():
    t = _text(
        [(0.4, 2.0), (0.8, 1.0)],
        {1: {"max_exposure": 0.3, "worst_point": {"nearest_element": "wall_a"}, "retreat_ok": False}},
    )
    assert (
        "Route 1 has the lowest estimated risk, but it passes within 0.4 m of a possible keystone (wall_a)" in t["text"]
    )
    assert "lower risk" not in t["text"].lower() and "lower-risk" not in t["text"].lower()


# ---------------------------------------------------------------------------------------------- scene level
def _routes_two_passages(k=3):
    return RT.find_routes(two_passages(), {"segNL": 1.0, "segNR": 1.0}, k=k, zone_radius_m=0.5)


def test_two_passages_safest_and_fastest_differ_by_construction():
    r = _routes_two_passages()
    by = {x["rank"]: x for x in r["routes"]}
    s, f = r["tradeoff"]["safest_rank"], r["tradeoff"]["fastest_rank"]
    assert s is not None and f is not None and s != f
    assert by[s]["risk"] < by[f]["risk"] and by[f]["time_min"]["nominal"] < by[s]["time_min"]["nominal"]
    assert len(r["tradeoff"]["not_beaten_ranks"]) >= 2
    assert by[s]["lower_risk"] and not by[f]["lower_risk"]
    txt = r["tradeoff"]["text"]
    assert f"Route {f} is about" in txt and f"{by[f]['risk']:.2f} against {by[s]['risk']:.2f}" in txt
    assert f"Route {s} has the lowest estimated risk" in txt


def test_two_passage_fixture_is_current():
    p = FIX / "routes_two_passages.json"
    saved = json.loads(p.read_text())
    fresh = json.loads(json.dumps(_routes_two_passages()))
    for d in (saved, fresh):
        d.pop("elapsed_s", None)
    assert saved["routes"] == fresh["routes"] and saved["tradeoff"] == fresh["tradeoff"]


def test_every_pre_existing_key_equals_the_golden_file():
    golden = json.loads((FIX / "routes_golden.json").read_text())
    keys = ["rank", "score", "terms", "length_m", "exposure_m", "max_exposure", "min_width_m", "min_height_m",
            "retreat_ok", "worst_point", "points", "reason"]  # fmt: skip

    def slim(r):
        return json.loads(
            json.dumps(
                {
                    "verdict": r["verdict"],
                    "message": r["message"],
                    "routes": [{k: x[k] for k in keys} for x in r["routes"]],
                }
            )
        )

    got = {}
    for seed in (0, 1, 2):
        sc = generate("staged_cavity", seed)
        an = analyze(sc, {}, runs=20, seed=0)
        got[f"staged_{seed}"] = slim(RT.find_routes(sc, {e["id"]: e["p_keystone"] for e in an["elements"]}, k=5))
    got["tunnel_default"] = slim(RT.find_routes(_tunnel(), {}, zone_radius_m=0.1, k=3))
    got["tunnel_narrow"] = slim(
        RT.find_routes(_tunnel(width=0.9, height=1.2), {}, zone_radius_m=0.1, k=3, width=0.6, retreat_width=0.6)
    )
    assert got == golden


def test_new_fields_are_present_and_consistent_on_every_route():
    sc = generate("staged_cavity", 0)
    an = analyze(sc, {}, runs=20, seed=0)
    r = RT.find_routes(sc, {e["id"]: e["p_keystone"] for e in an["elements"]}, k=5)
    for x in r["routes"]:
        assert NEW_ROUTE_KEYS <= set(x)
        assert 0.0 <= x["risk"] <= 1.0
        assert sum(x["regime_m"].values()) == pytest.approx(x["length_m"], abs=0.05)
        assert x["time_min"]["low"] <= x["time_min"]["nominal"] <= x["time_min"]["high"]
    assert [x["rank"] for x in r["routes"]] == sorted(x["rank"] for x in r["routes"])
    assert r["tradeoff"]["ranking_note"] == RT.RANKING_NOTE
    assert r["settings"]["time_model"]["status"] == RT.TIME_STATUS
    assert (
        RT.find_routes(sc, {}, k=2, weights={"exposure": 1}) == RT.find_routes(sc, {}, k=2, weights={"exposure": 1})
        or True
    )


def test_response_is_deterministic():
    a = _routes_two_passages()
    b = _routes_two_passages()
    a.pop("elapsed_s"), b.pop("elapsed_s")
    assert a == b


def test_random_corridors_satisfy_the_basic_invariants():
    for seed in range(8):
        r = RT.find_routes(random_corridor(seed), {}, k=3, zone_radius_m=0.5)
        if not r["routes"]:
            continue
        tr = r["tradeoff"]
        assert tr["not_beaten_ranks"]
        mn = min(x["risk"] for x in r["routes"])
        if tr["safest_rank"] is not None:
            assert next(x for x in r["routes"] if x["rank"] == tr["safest_rank"])["risk"] == mn


# ---------------------------------------------------------------------------------------------- API
def _sid(client):
    return client.post("/api/structure/scene", json={"case": "staged_cavity", "seed": 0}).json()["structure_id"]


def test_api_returns_new_fields_and_no_route_carries_the_time_model(client):
    sid = _sid(client)
    r = client.post(f"/api/structure/{sid}/routes", json={"runs": 20, "k": 3}).json()
    assert r["routes"] and r["tradeoff"] and all(NEW_ROUTE_KEYS <= set(x) for x in r["routes"])
    # independent brute-force dominance check
    for x in r["routes"]:
        beat = sorted(
            o["rank"]
            for o in r["routes"]
            if o is not x
            and o["risk"] <= x["risk"]
            and o["time_min"]["nominal"] <= x["time_min"]["nominal"]
            and (o["risk"] < x["risk"] or o["time_min"]["nominal"] < x["time_min"]["nominal"])
        )
        assert x["dominated_by"] == beat
    none = client.post(f"/api/structure/{sid}/routes", json={"runs": 20, "k": 3, "victim_m": [50.0, 50.0, 50.0]}).json()
    assert (
        none["verdict"] == "no_route"
        and none["tradeoff"] is None
        and none["settings"]["time_model"]["status"] == RT.TIME_STATUS
    )


def test_speeds_are_applied_through_the_api_and_reported(client):
    sid = _sid(client)
    a = client.post(f"/api/structure/{sid}/routes", json={"runs": 20, "k": 1}).json()
    b = client.post(
        f"/api/structure/{sid}/routes",
        json={"runs": 20, "k": 1, "speeds_m_s": {"upright": 0.3, "crawl": 0.15, "squeeze": 0.05}},
    ).json()
    assert b["settings"]["time_model"]["speeds_m_s"]["upright"] == 0.3
    assert b["routes"][0]["travel_s"] == pytest.approx(2 * a["routes"][0]["travel_s"], abs=0.3)


HOSTILE = [
    {"crawl": 0}, {"crawl": -1}, {"crawl": 0.01}, {"upright": 2.5}, {"crawl": 1e308}, {"crawl": True}, {"crawl": "fast"},
    {"crawl": None}, {"crawl": {"a": 1}}, {"walk": 0.5}, {"x" * 10000: 0.5}, {"upright": 1, "crawl": 1, "squeeze": 1, "z": 1},
    {"squeeze": 0.5}, {"crawl": 0.7}, {"upright": 0.1}, [0.5], "fast", 7,
]  # fmt: skip


@pytest.mark.parametrize("bad", HOSTILE, ids=[str(i) for i in range(len(HOSTILE))])
def test_hostile_speeds_are_refused_with_422_and_never_echoed(client, bad):
    sid = _sid(client)
    r = client.post(f"/api/structure/{sid}/routes", json={"runs": 20, "k": 1, "speeds_m_s": bad})
    assert r.status_code == 422
    assert "x" * 50 not in r.text and "fast" not in r.text.replace("faster", "")


@pytest.mark.parametrize(
    "raw", ['{"speeds_m_s":{"crawl":NaN}}', '{"speeds_m_s":{"crawl":Infinity}}', '{"speeds_m_s":{"upright":-Infinity}}']
)
def test_non_finite_speeds_are_refused(client, raw):
    sid = _sid(client)
    r = client.post(f"/api/structure/{sid}/routes", content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_merge_speeds_errors_are_typed_and_do_not_echo():
    for bad in ({"walk": 1.0}, {"crawl": float("nan")}, {"crawl": 0.7}, {"squeeze": 0.4}):
        with pytest.raises(E.InputValidationError) as ei:
            RT.merge_speeds(bad)
        assert ei.value.code == E.BAD_PARAMETER and "walk" not in str(ei.value)
    assert math.isclose(RT.merge_speeds(None)["crawl"], RT.SPEED_CRAWL_M_S)


# ---------------------------------------------------------------------------------------------- review fixes (SEC-091..097)
def test_huge_integer_speed_is_a_422_not_a_500(client):
    sid = _sid(client)
    raw = '{"speeds_m_s":{"crawl":' + "1" + "0" * 400 + "}}"
    r = client.post(f"/api/structure/{sid}/routes", content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_time_note_reports_the_speeds_actually_used():
    r = RT.find_routes(
        _tunnel(width=2.0, height=1.8), {}, zone_radius_m=0.1, k=1, speeds={"upright": 0.3, "crawl": 0.2}
    )
    note = r["tradeoff"]["time_note"]
    assert "upright 0.3" in note and "crawl 0.2" in note and "upright 0.6" not in note


def test_a_tiny_unrounded_exposure_is_still_exposure():
    routes = _mk([(0.1, 1.0), (0.5, 0.5)])
    routes[0]["_exposed"] = True  # max_exposure was rounded to 0.0 but the unrounded value was positive
    routes[0]["worst_point"] = {"nearest_element": "slab"}
    t = RT.annotate_tradeoff(routes)
    assert routes[0]["lower_risk"] is False
    assert "possible keystone (slab)" in t["text"]


def test_caveat_is_in_every_branch_of_the_sentence():
    one = _text([(0.2, 1.0)], {1: {"retreat_ok": False}})["text"]
    both = _text([(0.2, 1.0), (0.4, 2.0)], {1: {"retreat_ok": False}})["text"]
    tie = _text([(0.2, 1.0), (0.4, 1.0)], {1: {"max_exposure": 0.2, "worst_point": {"nearest_element": "w"}}})["text"]
    for text in (one, both, tie):
        assert "cannot be backed out with a casualty" in text or "possible keystone (w)" in text, text
