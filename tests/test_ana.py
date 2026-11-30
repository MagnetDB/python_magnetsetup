"""Tests for python_magnetsetup.ana: python_magnetgeo objects -> magnettools objects.

magnettools convention (C++): Filling_Factor = 1/N_turns of the element, current
density J per unit circuit current = N / S, lengths in m.
"""

import inspect
import json
import math
import shutil
from argparse import Namespace
from pathlib import Path

import pytest

mt = pytest.importorskip("magnettools.magnettools")
pmg = pytest.importorskip("python_magnetgeo")

from python_magnetgeo.Bitter import Bitter  # noqa: E402
from python_magnetgeo.Bitters import Bitters  # noqa: E402
from python_magnetgeo.enums import DetailLevel  # noqa: E402
from python_magnetgeo.Helix import Helix  # noqa: E402
from python_magnetgeo.Insert import Insert  # noqa: E402
from python_magnetgeo.ModelAxi import ModelAxi  # noqa: E402
from python_magnetgeo.Supra import Supra  # noqa: E402
from python_magnetgeo.Supras import Supras  # noqa: E402
from python_magnetgeo.SupraStructure import HTSInsert  # noqa: E402

from python_magnetsetup import ana  # noqa: E402
from python_magnetsetup.config import appenv  # noqa: E402

pmg.verify_class_registration()

DATA = Path(__file__).parent / "data"
MATERIAL = {"ElectricalConductivity": 5.0e7}

# M8 hybrid outsert (hifimagnet-projects/Hybrid/Hybrid.yaml), dimensions in mm, and
# the magnettools reference for the same coil read from the 2015 .d file
# (hifimagnet-projects/Hybride/12022015N.d) with mt.read_dfile.
HYBRID = {"r": [550.0, 913.0], "z": [-700.0, 700.0], "n": 1924}
L_REF = 3.036779078456936  # [H]
J_REF = 26.9e6  # [A/m2] in the .d file
BZ0_REF = 8.508726307350054  # [T] Bz(0, 0) at J_REF


def _env(geom: Path) -> appenv:
    """Application environment looking up geometries in *geom*."""
    return appenv(envfile=None, yaml_repo=str(geom))


def _write(obj, geom: Path) -> str:
    """Write *obj* as <name>.yaml in *geom*; return the file name."""
    obj.write_to_yaml(str(geom))
    return f"{obj.name}.yaml"


def _helix(name: str, r0: float) -> Helix:
    """Helix with 3 sections (2, 3, 2 turns) between z = -50 and 50 mm."""
    modelaxi = ModelAxi(f"{name}_axi", h=50.0, turns=[2.0, 3.0, 2.0], pitch=[10.0, 20.0, 10.0])
    return Helix(name, r=[r0, r0 + 5.0], z=[-60.0, 60.0], cutwidth=0.2, odd=True, dble=True, modelaxi=modelaxi)


def _insert(name: str, radii: list[float]) -> Insert:
    """Insert with one helix per inner radius in *radii* [mm]."""
    helices = [_helix(f"{name}_H{i + 1}", r0) for i, r0 in enumerate(radii)]
    return Insert(name, helices=helices, rings=[], currentleads=[], hangles=[], rangles=[])


def _bitter(name: str = "B") -> Bitter:
    """Bitter plate with 2 sections (2 and 3 turns) between z = -25 and 25 mm."""
    modelaxi = ModelAxi(f"{name}_axi", h=25.0, turns=[2.0, 3.0], pitch=[10.0, 10.0])
    return Bitter(name, r=[100.0, 150.0], z=[-30.0, 30.0], odd=True, modelaxi=modelaxi)


def _helix_config(insert: Insert) -> list[dict]:
    return [{"material": MATERIAL} for _ in insert.helices]


def _matrix_sum(elements) -> float:
    """Sum of the inductance matrix of *elements* in series [H]."""
    total = 0.0
    for i, a in enumerate(elements):
        for j, b in enumerate(elements):
            total += a.Inductance() if i == j else mt.Mutual(a, b)
    return total


def _hts() -> HTSInsert:
    return HTSInsert.fromcfg(str(DATA / "HTS.json"))


# ---------------------------------------------------------------------------
# Supras
# ---------------------------------------------------------------------------


def test_supra_none_matches_dfile_reference(tmp_path):
    """DetailLevel.NONE: one UnifMagnet equal to magnettools' own .d element."""
    supra = Supra("Hybrid", r=HYBRID["r"], z=HYBRID["z"], n=HYBRID["n"])
    geom = _write(Supras("HybridS", [supra], 500.0, 950.0), tmp_path)
    *_, umagnets, _ = ana.magnet_setup(_env(tmp_path), {"geom": geom, "Supra": [{}]})

    assert len(umagnets) == 1
    u = umagnets[0]
    assert (u.get_R_int(), u.get_R_ext()) == pytest.approx((0.55, 0.913))
    assert (u.get_Z_inf(), u.get_Z_sup()) == pytest.approx((-0.7, 0.7))
    assert u.get_Filling_Factor() == pytest.approx(1 / HYBRID["n"])
    assert u.Inductance() == pytest.approx(L_REF, rel=1e-9)
    current = J_REF * (0.913 - 0.55) * 1.4 / HYBRID["n"]  # circuit current [A]
    assert u.MagneticField(0.0, 0.0)[1] * current == pytest.approx(BZ0_REF, rel=1e-9)


def test_supra_none_inductance_scales_as_n2():
    """With Filling_Factor = 1/N the inductance is N**2 times the one-turn value."""
    supra = Supra("S", r=HYBRID["r"], z=HYBRID["z"], n=HYBRID["n"])
    u = ana.UMagnet(supra)
    one_turn = mt.UnifMagnet(
        u.get_R_ext(), u.get_R_int(), 2 * u.get_HalfHeight(), 1.0, u.get_Z_offset(), 1.0, 0.0
    )
    assert u.Inductance() == pytest.approx(HYBRID["n"] ** 2 * one_turn.Inductance(), rel=1e-9)


@pytest.mark.parametrize(
    ("detail", "count"),
    [(DetailLevel.DBLPANCAKE, 2), (DetailLevel.PANCAKE, 4), (DetailLevel.TAPE, 8)],
)
def test_supra_detail_levels(detail, count):
    """Element count, total turns, SI units, and inductance close to one element."""
    hts = _hts()
    elements = list(ana.UMagnets(hts, detail))

    assert len(elements) == count
    assert sum(1 / u.get_Filling_Factor() for u in elements) == pytest.approx(8)
    r0, r1 = hts.getR0() * 1e-3, hts.getR1() * 1e-3
    z0, z1 = (hts.getZ0() - hts.getH() / 2) * 1e-3, (hts.getZ0() + hts.getH() / 2) * 1e-3
    for u in elements:
        assert r0 - 1e-9 <= u.get_R_int() < u.get_R_ext() <= r1 + 1e-9
        assert z0 - 1e-9 <= u.get_Z_inf() < u.get_Z_sup() <= z1 + 1e-9

    whole = ana.UMagnet(Supra("S", r=[hts.getR0(), hts.getR1()], z=[z0 * 1e3, z1 * 1e3], n=8))
    # insulation gaps are the only difference with the single element
    assert _matrix_sum(elements) == pytest.approx(whole.Inductance(), rel=0.1)


def test_supra_detail_level_z_offset():
    """UMagnets(z_offset=...) shifts every element by z_offset [mm]."""
    hts = _hts()
    base = [u.get_Z_offset() for u in ana.UMagnets(hts, DetailLevel.PANCAKE)]
    shifted = [u.get_Z_offset() for u in ana.UMagnets(hts, DetailLevel.PANCAKE, z_offset=100.0)]
    assert shifted == pytest.approx([z + 0.1 for z in base])


def test_supra_unknown_detail_level_raises():
    with pytest.raises(ValueError):
        ana.UMagnets(_hts(), DetailLevel.NONE)


@pytest.mark.parametrize(("detail", "count"), [(DetailLevel.NONE, 1), (DetailLevel.PANCAKE, 4)])
def test_supra_struct_in_magnet_setup(tmp_path, detail, count):
    """A Supra with an HTS struct, off centre: struct found in the geometry paths, z kept."""
    shutil.copy(DATA / "HTS.json", tmp_path / "HTS.json")
    hts = _hts()
    zc = 100.0
    supra = Supra(
        "S", r=[hts.getR0(), hts.getR1()], z=[zc - hts.getH() / 2, zc + hts.getH() / 2],
        n=8, struct="HTS.json", detail=detail,
    )
    geom = _write(Supras("SS", [supra], 20.0, 40.0), tmp_path)
    *_, umagnets, _ = ana.magnet_setup(_env(tmp_path), {"geom": geom, "Supra": [{}]})

    assert len(umagnets) == count
    assert sum(1 / u.get_Filling_Factor() for u in umagnets) == pytest.approx(8)
    centre = sum(u.get_Z_offset() for u in umagnets) / len(umagnets)
    assert centre == pytest.approx(zc * 1e-3)


# ---------------------------------------------------------------------------
# Helices, Bitters
# ---------------------------------------------------------------------------


def test_bmagnet_sections():
    """BMagnet: one BitterMagnet per section, Filling_Factor = 1/n, J = n/(r1 ln(r2/r1) dz)."""
    assert "fillingfactor" not in inspect.signature(ana.BMagnet).parameters
    elements = list(ana.BMagnet(_bitter(), MATERIAL))

    assert len(elements) == 2
    r1, r2 = 0.100, 0.150
    for b, n, zc in zip(elements, (2.0, 3.0), (-0.015, 0.010), strict=True):
        dz = n * 0.010
        assert (b.get_R_int(), b.get_R_ext()) == pytest.approx((r1, r2))
        assert b.get_Z_offset() == pytest.approx(zc)
        assert b.get_Filling_Factor() == pytest.approx(1 / n)
        assert b.get_CurrentDensity() == pytest.approx(n / (r1 * math.log(r2 / r1) * dz))


def test_two_inserts_have_global_tube_indices(tmp_path):
    """Each Tube points to its own helices in the assembly-wide Helices vector."""
    inserts = [_insert("I1", [20.0, 30.0]), _insert("I2", [100.0, 110.0])]
    confdata = {
        "name": "site",
        "magnets": [{"geom": _write(i, tmp_path), "Helix": _helix_config(i)} for i in inserts],
    }
    tubes, helices, *_ = ana.assembly_setup(_env(tmp_path), confdata)

    assert len(tubes) == 4
    assert len(helices) == 12
    for tube in tubes:
        k0 = tube.get_index()
        for k in range(k0, k0 + tube.get_n_elem()):
            assert helices[k].get_R_int() == pytest.approx(tube.get_R_int())


def test_helix_config_mismatch_raises(tmp_path):
    insert = _insert("I1", [20.0, 30.0])
    confdata = {"geom": _write(insert, tmp_path), "Helix": _helix_config(insert)[:1]}
    with pytest.raises(ValueError, match="I1"):
        ana.magnet_setup(_env(tmp_path), confdata)


def test_bitter_config_mismatch_raises(tmp_path):
    bitters = Bitters("Bs", [_bitter("B1"), _bitter("B2")], 90.0, 160.0)
    confdata = {"geom": _write(bitters, tmp_path), "Bitter": [{"material": MATERIAL}]}
    with pytest.raises(ValueError, match="Bs"):
        ana.magnet_setup(_env(tmp_path), confdata)


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------


def test_setup_assembly(tmp_path, monkeypatch):
    """setup() on an assembly config reaches assembly_setup without TypeError."""
    monkeypatch.chdir(tmp_path)  # setup() may write <name>.yaml in the working directory
    # setup() looks the assembly yaml up with findfile, which raises when it is missing
    (tmp_path / "site.yaml").write_text("")
    insert = _insert("I1", [20.0, 30.0])
    confdata = {"name": "site", "magnets": [{"geom": _write(insert, tmp_path), "Helix": _helix_config(insert)}]}
    args = Namespace(wd="", debug=False, verbose=False)
    tubes, helices, *_ = ana.setup(_env(tmp_path), args, confdata, "site")
    assert len(helices) == 6


def test_main_requires_datafile():
    with pytest.raises(SystemExit):
        ana.main([])


def test_main_debug_runs(tmp_path, monkeypatch):
    """main() reads settings.env in the working directory (DATA_REPO/geometries)."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "settings.env").write_text(
        "URL_API = 'http://localhost:8000'\nCOMPUTE_SERVER = none\nVISU_SERVER = none\nDATA_REPO = .\n"
    )
    geometries = tmp_path / "geometries"
    geometries.mkdir()
    insert = _insert("I1", [20.0, 30.0])
    datafile = tmp_path / "I1-data.json"
    datafile.write_text(json.dumps({"geom": _write(insert, geometries), "Helix": _helix_config(insert)}))
    assert ana.main(["--debug", "--datafile", str(datafile)]) == 0
