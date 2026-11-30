"""Flux statistics templates restrict the evaluation to the solid side of channel faces.

With an Air domain the cooling channel faces are internal faces, which Feel++
evaluates on one side only (internalfaces_evaluation "one_side", the default):
on the Air side heat_T is 0. requires_markers_connection keeps the solid side.
"""

import json
from pathlib import Path

import pytest

from python_magnetsetup.jsonmodel import entry

TEMPLATES = Path(__file__).resolve().parents[1] / "python_magnetsetup" / "templates"
# cfpdes only: the CG/HDG thelec templates (no Air domain) are not changed
FLUX_TEMPLATES = sorted((TEMPLATES / "cfpdes").rglob("stats_Flux*.mustache"))
SOLID = ["H1_Cu1", "R1"]


def _flux_data(solid_markers: bool) -> dict:
    """One Stats_Flux entry, with or without the solid markers."""
    data = {
        "prefix": "Channel%1_1%",
        "markers": '["Channel%1_1%"]',
        "hw": "hw_Channel",
        "Tw": "Tw_Channel",
        "dTw": "dTw_Channel",
        "Zmin": "Zmin_Channel",
        "Zmax": "Zmax_Channel",
        "index_h": [[0, 1]],
        "index_z": [[0, -0.1, 0.1]],
    }
    if solid_markers:
        data["solid_markers"] = json.dumps(SOLID)
    return {"Stats_Flux": [data]}


def test_flux_templates_are_found():
    assert len(FLUX_TEMPLATES) >= 53


@pytest.mark.parametrize(
    "template", FLUX_TEMPLATES, ids=[str(p.relative_to(TEMPLATES)) for p in FLUX_TEMPLATES]
)
def test_flux_statistics_require_solid_markers(template):
    stats = entry(str(template), _flux_data(True))["Stats_Flux"]
    assert stats
    for stat in stats.values():
        assert stat["requires_markers_connection"] == SOLID


@pytest.mark.parametrize(
    "template", FLUX_TEMPLATES, ids=[str(p.relative_to(TEMPLATES)) for p in FLUX_TEMPLATES]
)
def test_flux_statistics_without_solid_markers(template):
    stats = entry(str(template), _flux_data(False))["Stats_Flux"]
    assert stats
    for stat in stats.values():
        assert "requires_markers_connection" not in stat
