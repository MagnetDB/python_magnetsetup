"""``magnet_setup()`` keeps every part of a multi-part Bitters / Supras magnet.

The per-part setup (``Bitter_setup`` / ``Supra_setup``) is replaced by a fake
that returns distinct dicts per part; the result must hold all parts.
"""

import pytest
from python_magnetgeo.Bitters import Bitters
from python_magnetgeo.Supras import Supras

import python_magnetsetup.setup as msetup


def _fake_part_setup(MyEnv, mname, obj, cad, method_data, templates, current, debug):
    """Per-part setup stand-in: everything is keyed by the part name ``obj["geom"]``."""
    part = obj["geom"]
    tdict = {
        "part_electric": [part],
        "part_thermic": [part],
        "init_temp": [{"name": mname, "prefix": "", "magnet_parts": [part]}],
        "power_magnet": [{"name": mname, "magnet_parts": [part]}],
        "T_magnet": [{"name": mname, "magnet_parts": [part]}],
        "temperature_initfile": "tini.h5",
    }
    tmat = {f"Conductor_{part}": {"sigma": 1.0}}
    tmodels = {"heat": {f"Conductor_{part}": {"expr": part}}}
    tpost = {"Current": [{"part_electric": [part]}], "Power": [{"part_electric": [part]}]}
    return tdict, tmat, tmodels, tpost


def _cad(cls, n_parts):
    cad = cls.__new__(cls)
    cad.name = "CAD"
    cad.innerbore = 1.0
    cad.outerbore = 2.0
    cad.magnets = [f"cad{i}" for i in range(1, n_parts + 1)]
    return cad


CASES = [(Bitters, "Bitter", "Bitter_setup"), (Supras, "Supra", "Supra_setup")]
# per-channel cooling: no Bitters-wide cooling channel (see test_bitters_mean_cooling.py)
METHOD = ["cfpdes", "static", "Axi", "thmag_hcurl", "meanH", "meter", "nonlinear"]


@pytest.fixture
def run(monkeypatch):
    def _run(cls, key, setup_name, n_parts):
        monkeypatch.setattr(msetup, setup_name, _fake_part_setup)
        parts = [f"P{i}" for i in range(1, n_parts + 1)]
        confdata = {key: [{"geom": part} for part in parts]}
        result = msetup.magnet_setup(None, "M", confdata, _cad(cls, n_parts), METHOD, {}, 1000.0)
        return parts, result

    return _run


@pytest.mark.parametrize("cls, key, setup_name", CASES)
def test_every_part_is_kept(run, cls, key, setup_name):
    parts, (mdict, mmat, mmodels, mpost) = run(cls, key, setup_name, 2)

    assert set(mmat) == {"Conductor_P1", "Conductor_P2"}
    assert set(mmodels["heat"]) == {"Conductor_P1", "Conductor_P2"}
    assert sorted(mdict["part_electric"]) == parts
    assert sorted(mdict["part_thermic"]) == parts
    for name in ("init_temp", "power_magnet", "T_magnet"):
        assert len(mdict[name]) == 1, name
        assert mdict[name][0]["name"] == "M"
        assert sorted(mdict[name][0]["magnet_parts"]) == parts
    for name in ("Current", "Power"):
        assert len(mpost[name]) == 1, name
        assert sorted(mpost[name][0]["part_electric"]) == parts


@pytest.mark.parametrize("cls, key, setup_name", CASES)
def test_one_part_magnet_is_unchanged(run, cls, key, setup_name):
    _parts, (mdict, mmat, mmodels, mpost) = run(cls, key, setup_name, 1)

    assert mmat == {"Conductor_P1": {"sigma": 1.0}}
    assert mmodels == {"heat": {"Conductor_P1": {"expr": "P1"}}}
    assert mdict["part_electric"] == ["P1"]
    assert mdict["init_temp"] == [{"name": "M", "prefix": "", "magnet_parts": ["P1"]}]
    assert mdict["temperature_initfile"] == "tini.h5"
    assert mpost == {"Current": [{"part_electric": ["P1"]}], "Power": [{"part_electric": ["P1"]}]}
