"""Bitters magnet without "H" in the cooling scenario (mean, grad): one cooling channel.

All the Bitter of a Bitters magnet share a single ``hw``, ``Tw``, ``dTw``
(``<mname>_Channel``, or ``Channel`` in a single-magnet setup); with "H" each
cooling slit has its own.
"""

from types import SimpleNamespace

import pytest
from python_magnetgeo.Bitter import Bitter
from python_magnetgeo.Bitters import Bitters
from python_magnetgeo.Contour2D import Contour2D
from python_magnetgeo.coolingslit import CoolingSlit
from python_magnetgeo.ModelAxi import ModelAxi

import python_magnetsetup.setup as msetup
from python_magnetsetup.jsonmodel import (
    bitters_cooling_name,
    create_params_bitter,
    create_params_bitters_cooling,
)

MEAN = ["cfpdes", "static", "Axi", "thmag_hcurl", "mean", "meter", "nonlinear"]
MEANH = MEAN[:4] + ["meanH"] + MEAN[5:]
GRAD = MEAN[:4] + ["grad"] + MEAN[5:]
GRADH = MEAN[:4] + ["gradH"] + MEAN[5:]


def _bitter(name, r, slit_r):
    """Bitter plate with one 20 mm section, end pieces and two hole rings."""
    contour = Contour2D("hole", [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]])
    slits = [CoolingSlit(f"{name}s{i}", x, 0.0, 10, 2.0, 3.0, contour) for i, x in enumerate(slit_r)]
    modelaxi = ModelAxi("helix", 10.0, [2.0], [10.0])
    return Bitter(name, r, [-15.0, 15.0], True, modelaxi, slits, None, r[0] - 0.5, r[1] + 0.5)


@pytest.fixture
def plates():
    return [_bitter("Bi", [100.0, 200.0], (120.0, 160.0)), _bitter("Be", [210.0, 300.0], (250.0,))]


def _params(data):
    return {p["name"]: p["value"] for p in data["Parameters"]}


def test_cooling_name():
    assert bitters_cooling_name("") == "Channel"
    assert bitters_cooling_name("M9B") == "M9B_Channel"


def test_one_channel_for_all_the_bitter(plates):
    """Dh: mean over every channel of every Bitter, Sh: total, Z: whole stack [m]."""
    params = _params(create_params_bitters_cooling("", plates, MEAN))

    assert set(params) == {f"{k}_Channel" for k in ("hw", "Tw", "dTw", "Dh", "Sh", "Zmin", "Zmax")}
    dh, sh = [], []
    for plate in plates:
        (_, pdh, psh, _, _) = plate.get_params()
        dh += pdh
        sh += psh
    assert params["Dh_Channel"] == pytest.approx(sum(dh) / len(dh) * 1e-3)
    assert params["Sh_Channel"] == pytest.approx(sum(sh) * 1e-6)
    assert params["Zmin_Channel"] == pytest.approx(-0.015)
    assert params["Zmax_Channel"] == pytest.approx(0.015)


def _gdata(plate):
    (nslits, dh, sh, zh, ff) = plate.get_params()
    return (plate.name, [f"{plate.name}_B1"], plate.modelaxi.turns, nslits, dh, sh, zh, ff, [])


@pytest.mark.parametrize(
    "method, per_slit", [(MEAN, False), (GRAD, False), (MEANH, True), (GRADH, True)]
)
def test_bitter_has_no_own_mean_channel(plates, method, per_slit):
    """A Bitter has per-slit cooling parameters with "H" only."""
    names = set(_params(create_params_bitter("", _gdata(plates[0]), method)))

    assert not {n for n in names if n.startswith("hw_") and "_Slit" not in n}
    assert bool({n for n in names if n.startswith("hw_Bi_Slit")}) is per_slit


@pytest.mark.parametrize("method, method_h", [(MEAN, MEANH), (GRAD, GRADH)])
def test_magnet_setup_adds_the_channel_once(monkeypatch, plates, method, method_h):
    """magnet_setup merges the shared channel once, after the Bitter parts."""

    def fake_part(MyEnv, mname, obj, cad, method_data, templates, current, debug):
        tdict = {
            "Parameters": [{"name": f"U_{cad.name}", "value": "1"}],
            "part_electric": [cad.name],
            "part_thermic": [cad.name],
            "init_temp": [{"name": mname, "prefix": "", "magnet_parts": [cad.name]}],
            "power_magnet": [{"name": mname, "magnet_parts": [cad.name]}],
            "T_magnet": [{"name": mname, "magnet_parts": [cad.name]}],
        }
        tpost = {"Current": [{"part_electric": [cad.name]}], "Power": [{"part_electric": [cad.name]}]}
        return (tdict, {}, {}, tpost)

    monkeypatch.setattr(msetup, "Bitter_setup", fake_part)
    cad = Bitters("Bs", plates, 99.5, 300.5)
    confdata = {"Bitter": [{"geom": p.name} for p in plates]}
    env = SimpleNamespace(yaml_repo=".")

    mdict, *_ = msetup.magnet_setup(env, "M9B", confdata, cad, method, {}, 1000.0)
    names = [p["name"] for p in mdict["Parameters"]]

    assert names.count("hw_M9B_Channel") == 1
    assert {"U_Bi", "U_Be", "Dh_M9B_Channel", "Sh_M9B_Channel"} <= set(names)

    mdict, *_ = msetup.magnet_setup(env, "M9B", confdata, cad, method_h, {}, 1000.0)
    assert not [p["name"] for p in mdict["Parameters"] if "Channel" in p["name"]]
