"""Offline guarantees for the algorithm and API layers (HG-1)."""

import socket

import pytest

from subsurface.localization.pipeline import localize
from subsurface.localization.synth import SynthConfig, generate


def test_guard_actually_blocks_external_connections():
    s = socket.socket()
    with pytest.raises(AssertionError, match="outbound network"):
        s.connect(("93.184.216.34", 80))
    s.close()


def test_pipeline_runs_with_external_network_forbidden():
    rec, gt = generate(SynthConfig(seed=2, snr_db=0.0))
    assert localize(rec, ground_truth=gt["source_m"]).status == "DETECTED"


def test_frontend_sources_reference_no_remote_urls():
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[1] / "frontend"
    hits = []
    for p in list((root / "src").rglob("*.ts")) + [root / "index.html"]:
        for m in re.finditer(r"https?://[^\s\"')]+", p.read_text()):
            hits.append((p.name, m.group(0)))
    assert hits == [], hits
