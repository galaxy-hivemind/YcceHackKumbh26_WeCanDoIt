#!/usr/bin/env python3
"""Write tests/fixtures/routes_two_passages.json: the two-passage scene's route answer in the API's shape.

The scene is constructed (src/subsurface/structure/constructed.py), the two side walls of the tight passage are flagged
as likely keystones. Used by the mocked Playwright test; it tests the UI contract, not the model."""

import json
from pathlib import Path

from subsurface.structure import routes as RT
from subsurface.structure.constructed import two_passages

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "routes_two_passages.json"


def build() -> dict:
    r = RT.find_routes(two_passages(), {"segNL": 1.0, "segNR": 1.0}, k=3, zone_radius_m=0.5)
    r.update(structure_id="0" * 32, keystone_notice="constructed scene", damage_table_status="not applied")
    r["elapsed_s"] = 0.0
    return json.loads(json.dumps(r))


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=1, sort_keys=True) + "\n")
    print(f"{OUT} written")
