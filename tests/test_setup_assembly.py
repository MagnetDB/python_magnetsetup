"""The assembly branch of ``setup()`` loads ``<name>.yaml`` from the geometry repo.

``findfile()`` returns a path string; ``setup()`` must pass it to
``getObject`` as is.
"""

from argparse import Namespace
from types import SimpleNamespace

import pytest

import python_magnetsetup.setup as msetup
from python_magnetsetup.config import appenv


class _StopAfterLoad(Exception):
    """Raised by the fake assembly_setup to stop setup() right after the YAML load."""


def test_assembly_yaml_path_is_passed_to_getobject(tmp_path, monkeypatch):
    geom = tmp_path / "geometries"
    geom.mkdir()
    (geom / "ASSY.yaml").write_text("name: ASSY\n")
    wd = tmp_path / "wd"
    wd.mkdir()
    monkeypatch.chdir(tmp_path)  # setup() changes directory; restored at teardown

    loaded = []

    def fake_get_object(path):
        loaded.append(path)
        return SimpleNamespace(name="ASSY")

    def fake_assembly_setup(*args, **kwargs):
        raise _StopAfterLoad

    monkeypatch.setattr("python_magnetgeo.utils.getObject", fake_get_object)
    monkeypatch.setattr(msetup, "assembly_setup", fake_assembly_setup)

    env = appenv(envfile=None, yaml_repo=str(geom))
    args = Namespace(method="cfpdes", time="static", geom="Axi", model="thelec",
                     cooling="mean", nonlinear=False, wd=str(wd), debug=False, verbose=False)

    with pytest.raises(_StopAfterLoad):
        msetup.setup(env, args, {"name": "ASSY", "magnets": []}, "ASSY", {})

    assert loaded == [str(geom / "ASSY.yaml")]
