"""ITERATION_010: perception (photo patches -> suggested sheet values)."""

import base64

import numpy as np
import pytest
from fastapi.testclient import TestClient

from subsurface import errors as E
from subsurface.api import structure as api_structure
from subsurface.api.app import app
from subsurface.perception import calibration as C
from subsurface.perception import model as M
from subsurface.perception import quality, render
from subsurface.perception import service as S


def _arrays(rng, scale=0.2):
    ch = (3, *M.CHANNELS)
    a = {}
    for i, k in enumerate(("c1", "c2", "c3")):
        a[k + "w"] = rng.normal(0, scale, (ch[i + 1], ch[i], 3, 3)).astype(np.float32)
        a[k + "b"] = rng.normal(0, 0.05, ch[i + 1]).astype(np.float32)
    a["dw"] = rng.normal(0, scale, (len(M.DEFECTS), ch[-1])).astype(np.float32)
    a["db"] = rng.normal(0, 0.1, len(M.DEFECTS)).astype(np.float32)
    a["mw"] = rng.normal(0, scale, (len(M.MATERIALS), ch[-1])).astype(np.float32)
    a["mb"] = rng.normal(0, 0.1, len(M.MATERIALS)).astype(np.float32)
    return a


def _fixed(db, mb):
    """A model whose output ignores the image: all convolution weights zero, so logits equal the head biases."""
    a = _arrays(np.random.default_rng(0))
    for k in ("c1w", "c1b", "c2w", "c2b", "c3w", "c3b", "dw", "mw"):
        a[k] = np.zeros_like(a[k])
    a["db"], a["mb"] = np.asarray(db, np.float32), np.asarray(mb, np.float32)
    return M.Perceiver(a, {})


def _textured(n=16, seed=0, mean=130, amp=40):
    # blocky texture (8 x 8 random cells of 4 px, light jitter): photograph-like spatial correlation, unlike pixel noise
    rng = np.random.default_rng(seed)
    cells = rng.normal(mean, amp, (n, 8, 8, 3)).repeat(4, axis=1).repeat(4, axis=2)
    return np.clip(cells + rng.normal(0, 2, cells.shape), 0, 255).astype(np.uint8)


def _b64(p):
    return base64.b64encode(p.tobytes()).decode()


# ---- the NumPy forward pass against torch and against a hand calculation ----------------------------------------------
def test_conv_matches_a_hand_calculation_for_an_impulse():
    x = np.zeros((1, 1, 6, 6), np.float32)
    x[0, 0, 2, 3] = 2.0
    w = np.arange(9, dtype=np.float32).reshape(1, 1, 3, 3)  # kernel rows 0..8
    out = M._conv(x, w, np.array([0.5], np.float32))[0, 0]
    # cross-correlation: output(y, x) = sum w[i, j] * in[y + i - 1, x + j - 1] + b
    assert out[2, 3] == pytest.approx(2 * w[0, 0, 1, 1] + 0.5)  # impulse under the kernel centre
    assert out[1, 2] == pytest.approx(2 * w[0, 0, 2, 2] + 0.5)  # impulse at offset (+1, +1) from this output
    assert out[0, 0] == pytest.approx(0.5)


def test_forward_matches_torch():
    torch = pytest.importorskip("torch")
    a = _arrays(np.random.default_rng(1))
    p = M.Perceiver(a, {})
    x = _textured(5, seed=3)
    t = torch.from_numpy(M.preprocess(x))
    for k in ("c1", "c2", "c3"):
        t = torch.nn.functional.max_pool2d(
            torch.relu(
                torch.nn.functional.conv2d(t, torch.from_numpy(a[k + "w"]), torch.from_numpy(a[k + "b"]), padding=1)
            ),
            2,
        )
    g = t.mean(dim=(2, 3))
    ld = (g @ torch.from_numpy(a["dw"]).T + torch.from_numpy(a["db"])).numpy()
    lm = (g @ torch.from_numpy(a["mw"]).T + torch.from_numpy(a["mb"])).numpy()
    ours_d, ours_m = p.logits(x)
    assert np.allclose(ours_d, ld, atol=1e-4) and np.allclose(ours_m, lm, atol=1e-4)


def test_predict_applies_temperature_and_probabilities_are_valid():
    p = _fixed([2.0, -2.0, 0, 0, 0], [0, 0, 3.0, 0])
    p.t_def = 2.0
    r = p.predict(_textured(4))
    assert r["defects"][0, 0] == pytest.approx(1 / (1 + np.exp(-1.0)), rel=1e-5)  # sigmoid(2 / 2)
    assert np.allclose(r["material"].sum(axis=1), 1.0) and r["material"][0].argmax() == 2


# ---- model file: checksum, shape, finite, missing -------------------------------------------------------------------------
def test_save_and_load_round_trip_and_tampering_is_detected(tmp_path):
    a = _arrays(np.random.default_rng(2))
    path = tmp_path / "m.npz"
    digest = M.save(path, a, {"temperature_defects": 1.3, "temperature_material": 0.8})
    p = M.load(path)
    assert p.checksum() == digest and p.t_def == pytest.approx(1.3)
    z = dict(np.load(path, allow_pickle=False))
    z["dw"] = z["dw"] + 1.0
    np.savez(tmp_path / "bad.npz", **z)
    with pytest.raises(E.InputValidationError, match="checksum"):
        M.load(tmp_path / "bad.npz")
    z = dict(np.load(path, allow_pickle=False))
    z["c1w"] = z["c1w"][:, :, :2, :]
    np.savez(tmp_path / "shape.npz", **z)
    with pytest.raises(E.InputValidationError, match="shape"):
        M.load(tmp_path / "shape.npz")
    z = dict(np.load(path, allow_pickle=False))
    del z["mb"]
    np.savez(tmp_path / "miss.npz", **z)
    with pytest.raises(E.InputValidationError, match="incomplete"):
        M.load(tmp_path / "miss.npz")
    with pytest.raises(E.InputValidationError) as ei:
        M.load(tmp_path / "nope.npz")
    assert ei.value.code == E.MODEL_MISSING


def test_non_finite_weights_are_refused(tmp_path):
    a = _arrays(np.random.default_rng(2))
    a["c2w"][0, 0, 0, 0] = np.nan
    M.save(tmp_path / "nan.npz", a, {})
    with pytest.raises(E.InputValidationError, match="non-finite"):
        M.load(tmp_path / "nan.npz")


# ---- calibration ------------------------------------------------------------------------------------------------------------
def test_ece_hand_computed_case():
    conf = np.array([0.9, 0.9, 0.9, 0.9, 0.6, 0.6])
    ok = np.array([1, 1, 1, 0, 1, 0])
    # bin [0.9,1.0]: 4 items, accuracy 0.75, mean conf 0.9 -> 4/6 * 0.15 ; bin [0.6,0.7): 2 items, acc 0.5, conf 0.6 -> 2/6 * 0.1
    assert C.ece(conf, ok) == pytest.approx(4 / 6 * 0.15 + 2 / 6 * 0.1)


def test_temperature_scaling_recovers_the_true_temperature_and_lowers_ece():
    rng = np.random.default_rng(0)
    z = rng.normal(0, 3, 20000)
    y = (rng.random(20000) < 1 / (1 + np.exp(-z / 2.5))).astype(
        float
    )  # true temperature 2.5: raw logits are over-confident
    t = C.fit_temperature(lambda tt: C.bce(z, y, tt))
    assert t == pytest.approx(2.5, rel=0.06)
    p_raw, p_cal = 1 / (1 + np.exp(-z)), 1 / (1 + np.exp(-z / t))
    assert C.ece(*C.binary_confidence(p_cal, y)) < C.ece(*C.binary_confidence(p_raw, y)) / 3


def test_softmax_temperature_and_wilson_interval():
    rng = np.random.default_rng(1)
    lg = rng.normal(0, 3, (6000, 4))
    p = np.exp(lg / 2.0) / np.exp(lg / 2.0).sum(1, keepdims=True)
    idx = np.array([rng.choice(4, p=row) for row in p])
    assert C.fit_temperature(lambda t: C.nll(lg, idx, t)) == pytest.approx(2.0, rel=0.1)
    lo, hi = C.wilson(50, 100)
    assert lo == pytest.approx(0.4038, abs=1e-3) and hi == pytest.approx(0.5962, abs=1e-3)
    assert C.wilson(0, 0) == (0.0, 1.0)


# ---- renderer ---------------------------------------------------------------------------------------------------------------
def test_renderer_is_deterministic_and_labels_follow_the_rules():
    x1, y1, m1 = render.make_set(60, 5)
    x2, y2, m2 = render.make_set(60, 5)
    assert np.array_equal(x1, x2) and np.array_equal(y1, y2) and np.array_equal(m1, m2)
    steel_or_timber = np.isin(m1, [2, 3])
    assert (y1[steel_or_timber][:, 1] == 0).all() and (y1[steel_or_timber][:, 2] == 0).all()  # no spalling or rebar
    assert 0.1 < y1[:, 0].mean() < 0.4  # crack prevalence near the 0.22 design value


def test_a_crack_changes_the_pixels_and_degradation_has_the_stated_effect():
    rng = np.random.default_rng(3)
    plain = render.render_patch(np.random.default_rng(3), "concrete", {})
    cracked = render.render_patch(np.random.default_rng(3), "concrete", {"crack": True})
    assert np.abs(plain - cracked).max() > 40 and np.array_equal(
        plain, render.render_patch(np.random.default_rng(3), "concrete", {})
    )
    assert quality.luma(render.degrade(plain, "dark", rng)).mean() < 0.4 * quality.luma(plain).mean()
    assert (
        quality.metrics(render.degrade(plain, "blur", rng)[None].astype(np.uint8))["sharpness"]
        < 0.05 * quality.metrics(plain[None].astype(np.uint8))["sharpness"]
    )
    with pytest.raises(ValueError):
        render.degrade(plain, "nonsense", rng)


# ---- quality gate -----------------------------------------------------------------------------------------------------------
def test_quality_gate_rejects_dark_flat_and_blurred_images_and_accepts_a_sharp_one():
    sharp = _textured(16, 1)
    assert quality.check(sharp)["usable"]
    dark = (sharp * 0.2).astype(np.uint8)
    r = quality.check(dark)
    assert not r["usable"] and "too dark" in r["reasons"]
    flat = np.full((16, 32, 32, 3), 128, np.uint8)
    r = quality.check(flat)
    assert not r["usable"] and any("contrast" in x for x in r["reasons"]) and any("blurry" in x for x in r["reasons"])
    from scipy.ndimage import gaussian_filter

    blurred = gaussian_filter(sharp.astype(np.float32), sigma=(0, 4, 4, 0)).astype(np.uint8)
    assert not quality.check(blurred)["usable"]


# ---- mapping: nothing below the threshold is filled -----------------------------------------------------------------------
def test_low_confidence_suggestions_are_not_filled():
    p = _fixed([0.0] * 5, [0.0] * 4)  # p = 0.5 everywhere
    r = S.perceive(p, _textured(100), threshold=0.7)
    assert r["suggestions"] and all(s["status"] == "ask_the_soldier" and s["value"] is None for s in r["suggestions"])
    assert all("ask the soldier" in s["note"].lower() for s in r["suggestions"])


def test_confident_suggestions_map_to_sheet_values_with_the_measured_photo_precision():
    # defects: spalling, rebar and corrosion present in every tile; no crack; material steel
    p = _fixed([-6, 6, 6, 6, -6], [0, 0, 6, 0])
    r = S.perceive(p, _textured(100), threshold=0.7)
    by = {s["field"]: s for s in r["suggestions"]}
    assert (
        by["spalling"]["value"] == "severe" and by["corrosion"]["value"] == "heavy"
    )  # every tile positive: 100 % area
    assert by["exposed_rebar"]["value"] is True
    for f, cls in (("spalling", "spalling"), ("corrosion", "corrosion_stain"), ("exposed_rebar", "exposed_rebar")):
        assert by[f]["status"] == "suggested" and by[f]["confidence"] == pytest.approx(S.PHOTO_PRECISION[cls], abs=1e-3)
        assert by[f]["band"] == "medium"  # the measured precision is about 0.76-0.80, never shown as 'high'
    # not seen is never turned into "none" / False, cracks are never detected, and material is never filled
    assert by["crack_pattern"]["status"] == "ask_the_soldier" and by["crack_pattern"]["value"] is None
    assert "NOT evidence" in by["crack_pattern"]["note"]
    assert by["material"]["status"] == "ask_the_soldier" and by["material"]["value"] is None
    assert r["material_guess"]["value"] == "steel" and "mislabels real" in by["material"]["note"]
    assert r["domain_gap"] in r["notice"] and "not validated on collapsed buildings" in r["domain_gap"]


def test_a_higher_requested_confidence_than_the_measured_precision_fills_nothing():
    p = _fixed([-6, 6, 6, 6, -6], [0, 0, 6, 0])
    r = S.perceive(p, _textured(100), threshold=0.9)
    assert all(s["status"] == "ask_the_soldier" and s["value"] is None for s in r["suggestions"])


def test_cracks_are_never_detected_from_photos_and_there_is_no_width_field():
    p = _fixed([6, -6, -6, -6, 6], [6, 0, 0, 0])  # the model says crack and efflorescence everywhere
    r = S.perceive(p, _textured(100), threshold=0.7)
    fields = {s["field"] for s in r["suggestions"]}
    assert "crack_width_mm" not in fields
    by = {s["field"]: s for s in r["suggestions"]}
    assert (
        by["crack_pattern"]["status"] == "ask_the_soldier"
        and "not detected from photos at all" in by["crack_pattern"]["note"]
    )
    assert r["observations"] == []


def test_whole_photo_rule_needs_enough_positive_tiles_scaled_to_the_photo_size():
    def col(n, n_pos, j=1):
        pd = np.zeros((n, 5))
        pd[:n_pos, j] = 0.9
        return pd

    # spalling needs K = 5 tiles for a photo of about 150 tiles
    assert S.presence(col(150, 5), "spalling")[0] and not S.presence(col(150, 4), "spalling")[0]
    assert S.presence(col(30, 1), "spalling")[0] is True  # 5 * 30 / 150 = 1 tile for a small photo
    assert not S.presence(col(150, 150), "efflorescence")[0] and not S.presence(col(150, 150), "crack")[0]
    ok, conf, frac = S.presence(col(100, 40), "spalling")
    assert ok and conf == S.PHOTO_PRECISION["spalling"] and frac == pytest.approx(0.4)
    # a tile only counts at or above the calibrated tile threshold
    pd = np.zeros((150, 5))
    pd[:50, 1] = S.TILE_THRESHOLD - 0.01
    assert not S.presence(pd, "spalling")[0]


def test_measured_precision_constants_equal_the_recorded_whole_photo_evaluation():
    import json
    from pathlib import Path

    d = json.loads((Path(__file__).resolve().parent.parent / "docs/quality/eval_perception_images.json").read_text())
    for cls, prec in S.PHOTO_PRECISION.items():
        assert d["classes"][cls]["chosen_k"] == S.PRESENCE_MIN_TILES[cls]
        assert prec == pytest.approx(d["classes"][cls]["test"]["precision"], abs=5e-5)
    for cls in ("crack", "efflorescence"):
        assert d["classes"][cls]["chosen_k"] is None  # never reached the precision bar on the tuning photos
    assert d["threshold"] == S.TILE_THRESHOLD


def test_severity_uses_the_area_share_of_positive_patches():
    # a model cannot be image-dependent with zero conv weights, so check the cut-off arithmetic through a mixed set:
    p = _fixed([-6, 6, -6, -6, -6], [0, 0, 0, 6])
    r = S.perceive(p, _textured(100), threshold=0.7)
    assert {s["field"]: s["value"] for s in r["suggestions"]}["spalling"] == "severe"
    assert S.AREA_SEVERE == 0.25


def test_unusable_photo_fills_nothing_and_says_why():
    p = _fixed([6] * 5, [6, 0, 0, 0])
    r = S.perceive(p, np.zeros((16, 32, 32, 3), np.uint8))
    assert (
        r["suggestions"] == []
        and r["observations"] == []
        and "not usable" in r["message"]
        and not r["quality"]["usable"]
    )


def test_threshold_is_validated():
    p = _fixed([0.0] * 5, [0.0] * 4)
    for bad in (0.1, 0.5, 1.0, True, "0.7"):
        with pytest.raises(E.InputValidationError):
            S.perceive(p, _textured(8), threshold=bad)


# ---- hostile pixel input ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("n", [0, 3, 193, True, 4.0])
def test_decode_rejects_bad_patch_counts(n):
    with pytest.raises(E.InputValidationError):
        S.decode_patches(_b64(_textured(4)), n)


def test_decode_rejects_bad_base64_wrong_length_wrong_size_and_oversize():
    good = _b64(_textured(4))
    assert S.decode_patches(good, 4).shape == (4, 32, 32, 3)
    with pytest.raises(E.InputValidationError, match="base64"):
        S.decode_patches("!!!not base64!!!", 4)
    with pytest.raises(E.InputValidationError) as e:
        S.decode_patches(_b64(_textured(5)), 4)
    assert e.value.code == E.FILE_TOO_LARGE
    with pytest.raises(E.InputValidationError) as e:
        S.decode_patches(_b64(_textured(3)), 4)
    assert e.value.code == E.SHAPE_MISMATCH
    with pytest.raises(E.InputValidationError) as e:
        S.decode_patches(good, 4, size=16)
    assert e.value.code == E.SHAPE_MISMATCH
    with pytest.raises(E.InputValidationError):
        S.decode_patches(None, 4)  # type: ignore[arg-type]


# ---- API --------------------------------------------------------------------------------------------------------------------
def _client():
    return TestClient(app, base_url="http://127.0.0.1:8765", headers={"host": "127.0.0.1:8765"})


@pytest.fixture
def fixed_model(monkeypatch):
    monkeypatch.setattr(api_structure, "_perceiver", _fixed([-6, 6, 6, 6, -6], [0, 0, 6, 0]))


def _sid(c):
    return c.post("/api/structure/scene", json={"case": "arch_with_keystone", "seed": 1}).json()["structure_id"]


def test_perceive_endpoint_returns_suggestions_and_does_not_write_the_sheet(fixed_model):
    c = _client()
    sid = _sid(c)
    r = c.post(
        f"/api/structure/{sid}/perceive",
        json={"n_patches": 8, "size": 32, "patches_b64": _b64(_textured(8)), "threshold": 0.7},
    )
    assert r.status_code == 200
    j = r.json()
    assert j["structure_id"] == sid and j["material_guess"]["value"] == "steel"
    assert all(s["value"] is None for s in j["suggestions"] if s["field"] == "material")
    assert c.get(f"/api/structure/{sid}").json()["sheet"]["fields"] == {}  # suggestions only


def test_accepting_a_suggestion_is_an_ai_value_that_a_person_can_override_and_that_cannot_overwrite_a_person(
    fixed_model,
):
    c = _client()
    sid = _sid(c)
    ok = c.patch(
        f"/api/structure/{sid}/sheet",
        json={"field": "exposed_rebar", "value": True, "source": "ai", "confidence": 0.93, "updated_by": "photo model"},
    )
    assert ok.status_code == 200 and ok.json()["fields"]["exposed_rebar"]["source"] == "ai"
    assert (
        c.patch(
            f"/api/structure/{sid}/sheet", json={"field": "spalling", "value": "none", "source": "manual"}
        ).status_code
        == 200
    )
    blocked = c.patch(
        f"/api/structure/{sid}/sheet", json={"field": "spalling", "value": "severe", "source": "ai", "confidence": 0.9}
    )
    assert blocked.status_code == 422 and blocked.json()["code"] == E.PROTECTED_VALUE


def test_perceive_endpoint_validation(fixed_model):
    c = _client()
    sid = _sid(c)
    url = f"/api/structure/{sid}/perceive"
    body = {"n_patches": 4, "patches_b64": _b64(_textured(4))}
    assert c.post(url, json={**body, "extra": 1}).status_code == 422
    assert c.post(url, json={**body, "n_patches": 3}).status_code == 422
    assert c.post(url, json={**body, "patches_b64": "AAAA"}).status_code == 422
    assert c.post(url, json={**body, "threshold": 0.2}).status_code == 422
    assert c.post(url, json={**body, "size": 16}).status_code == 422
    assert c.post("/api/structure/" + "0" * 32 + "/perceive", json=body).status_code in (404, 422)
    big = {"n_patches": 192, "patches_b64": "A" * 800_000}
    assert c.post(url, json=big).status_code in (413, 422)


def test_missing_model_gives_a_typed_error(monkeypatch, tmp_path):
    orig = M.load
    monkeypatch.setattr(api_structure, "_perceiver", None)
    monkeypatch.setattr(api_structure.PM, "load", lambda: orig(tmp_path / "none.npz"))
    c = _client()
    sid = _sid(c)
    r = c.post(f"/api/structure/{sid}/perceive", json={"n_patches": 4, "patches_b64": _b64(_textured(4))})
    assert r.status_code == 422 and r.json()["code"] == E.MODEL_MISSING


# ---- the real trained model (skipped when it has not been trained on this machine) ---------------------------------------
real = pytest.mark.skipif(
    not M.MODEL_PATH.is_file(), reason="models/perception_v1.npz not trained (scripts/train_perception.py)"
)


@real
def test_trained_model_is_better_than_chance_on_a_fresh_synthetic_set_and_is_deterministic():
    p = M.load()
    x, y, m = render.make_set(600, 424242)
    r1, r2 = p.predict(x), p.predict(x)
    assert np.array_equal(r1["defects"], r2["defects"])
    acc_m = (r1["material"].argmax(1) == m).mean()
    assert acc_m > 0.85
    acc_d = ((r1["defects"] >= 0.5) == (y >= 0.5)).mean(axis=0)
    assert (acc_d > 0.7).all(), acc_d


def test_photos_far_outside_the_measured_tile_count_get_no_suggestions():
    p = _fixed([-6, 6, 6, 6, -6], [0, 0, 6, 0])
    for n in (4, 20, 74):
        r = S.perceive(p, _textured(n), threshold=0.7)
        assert all(s["status"] == "ask_the_soldier" and s["value"] is None for s in r["suggestions"])
        assert "only measured" in r["message"]
    r = S.perceive(p, _textured(80), threshold=0.7)
    assert any(s["status"] == "suggested" for s in r["suggestions"])


def test_suggestion_note_states_the_measured_interval_and_severity_caveat():
    p = _fixed([-6, 6, 6, 6, -6], [0, 0, 6, 0])
    by = {s["field"]: s for s in S.perceive(p, _textured(100), threshold=0.7)["suggestions"]}
    assert "95% interval 0.65 to 0.84" in by["spalling"]["note"] and "confirm it" in by["spalling"]["note"]


def test_perceive_is_refused_with_busy_when_both_slots_are_taken():
    import subsurface.api.structure as st

    assert st._perceive_slot.acquire(blocking=False) and st._perceive_slot.acquire(blocking=False)
    try:
        c = _client()
        sid = _sid(c)
        r = c.post(
            f"/api/structure/{sid}/perceive",
            json={"n_patches": 8, "size": 32, "patches_b64": _b64(_textured(8)), "threshold": 0.7},
        )
        assert r.status_code == 503 and r.json()["detail"]["code"] == "BUSY"
    finally:
        st._perceive_slot.release()
        st._perceive_slot.release()


def test_pure_noise_and_gradients_are_not_usable_photographs_and_fill_nothing():
    rng = np.random.default_rng(3)
    noise = np.clip(rng.normal(128, 40, (150, 32, 32, 3)), 0, 255).astype(np.uint8)
    grad = np.tile(np.linspace(40, 220, 32).astype(np.uint8)[None, None, :, None], (150, 32, 1, 3))
    p = _fixed([-6, 6, 6, 6, -6], [0, 0, 6, 0])
    r = S.perceive(p, noise)
    assert not r["quality"]["usable"] and "noise" in r["message"] and r["suggestions"] == []
    assert not S.perceive(p, grad)["quality"]["usable"]  # a smooth ramp has no sharpness


def test_noise_ratio_of_real_codebrim_tiles_stays_below_the_gate():
    import pathlib

    f = pathlib.Path(__file__).resolve().parent.parent / "data/cache/codebrim_patches.npz"
    if not f.exists():
        pytest.skip("CODEBRIM patches not extracted on this machine")
    z = np.load(f, allow_pickle=False)
    te = z["split"] == 2
    ids = z["image_id"][te]
    bad = 0
    for i in np.unique(ids):
        tiles = z["X"][te][ids == i]
        if len(tiles) >= 4 and quality.metrics(tiles)["noise_ratio"] > quality.GATE["max_noise_ratio"]:
            bad += 1
    assert bad == 0


def test_no_patch_split_shares_a_source_photo():
    import pathlib

    f = pathlib.Path(__file__).resolve().parent.parent / "data/cache/codebrim_patches.npz"
    if not f.exists():
        pytest.skip("CODEBRIM patches not extracted on this machine")
    z = np.load(f, allow_pickle=False)
    sets = [set(z["image_id"][z["split"] == k].tolist()) for k in (0, 1, 2)]
    assert not (sets[0] & sets[1]) and not (sets[0] & sets[2]) and not (sets[1] & sets[2])
