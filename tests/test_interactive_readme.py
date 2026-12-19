"""The interactive README is generated from the recorded evaluation files and works offline."""

import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _gen():
    spec = importlib.util.spec_from_file_location("mkreadme", ROOT / "scripts/make_interactive_readme.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_page_on_disk_equals_the_generated_page():
    assert (ROOT / "docs/interactive-readme.html").read_text() == _gen().build()


def test_page_has_no_network_references_and_no_external_assets():
    page = (ROOT / "docs/interactive-readme.html").read_text()
    assert not re.search(r"<(script|link|img|iframe)[^>]+(src|href)=", page)
    assert not re.search(r"https?://(?!127\.0\.0\.1)", page)
    assert "@import" not in page and "fetch(" not in page


def test_every_measured_figure_is_the_recorded_one():
    page = (ROOT / "docs/interactive-readme.html").read_text()
    img = json.loads((ROOT / "docs/quality/eval_perception_images.json").read_text())
    ovl = json.loads((ROOT / "docs/quality/eval_overlay.json").read_text())
    for cls in ("spalling", "exposed_rebar", "corrosion_stain"):
        assert f"{img['classes'][cls]['test']['precision']:.2f}" in page
        assert f"{ovl['classes'][cls]['overlay_precision']:.2f}" in page
        assert f'"precision": {round(img["classes"][cls]["test"]["precision"], 4)}' in page  # the slider data
    assert str(img["n_photos"]["test"]) in page


def test_page_keeps_the_honesty_statements():
    page = (ROOT / "docs/interactive-readme.html").read_text()
    for s in (
        "certified safety assessment",
        "Unshaded does not mean undamaged",
        "not validated",
    ):
        assert s.lower() in page.lower()
