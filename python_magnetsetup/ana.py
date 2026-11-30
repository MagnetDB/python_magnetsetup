"""Console script for linking python_magnetsetup and python_magnettoos."""

import argparse
import math
import os
import sys

import yaml

from .config import appenv, loadconfig
from .file_utils import MyOpen, findfile, search_paths
from .logging_config import get_logger

# from .objects import load_object, load_object_from_db
from .objects import load_object

logger = get_logger(__name__)

from typing import Any

import magnettools.magnettools as mt


def HMagnet(
    MyEnv: appenv,
    struct: Any,
    data: dict,
    debug: bool = False,
) -> tuple[Any, Any, Any]:
    """
    Build a MagnetTools helix-magnet representation of an Insert.

    Each helix is modelled as a :class:`mt.BitterMagnet` via :func:`BMagnet`.
    The geometry is read from the YAML file referenced in *data*.

    :param MyEnv: Application environment (provides search paths).
    :param struct: CAD geometry object for the Insert.
    :param data: Configuration dict containing a ``'Helix'`` list with
        ``'geom'`` and ``'material'`` entries.
    :param debug: Enable debug output.
    :return: Tuple of (Tubes, Helices, OHelices) as
        ``(mt.VectorOfTubes, mt.VectorOfBitters, mt.VectorOfBitters)``.
    """

    logger.debug(f"HMagnet: {data}")

    # how to create Tubes??
    # Tube(const int n= len(struct.modelaxi.turns), const MyDouble r1 = struct.r[0], const MyDouble r2 = struct.r[1], const MyDouble l = struct.modelaxi.h??)

    Tubes = mt.VectorOfTubes()
    Helices = mt.VectorOfBitters()
    OHelices = mt.VectorOfBitters()

    # Register YAML constructors for lazy loading
    import python_magnetgeo as pmg

    pmg.verify_class_registration()

    if len(struct.helices) != len(data["Helix"]):
        raise ValueError(
            f"{struct.name}: {len(struct.helices)} helices in the geometry, "
            f"{len(data['Helix'])} in the configuration"
        )
    index = 0
    for helix, helix_data in zip(struct.helices, data["Helix"], strict=True):
        material = helix_data["material"]
        nturns = len(helix.modelaxi.turns)
        logger.debug(f"nturns: {nturns}")
        r1 = helix.r[0]
        r2 = helix.r[1]
        h = helix.modelaxi.h
        Tube = mt.Tube(nturns, r1 * 1.0e-3, r2 * 1.0e-3, h * 1.0e-3)
        Tube.set_index(index)
        logger.debug(f"index: {index}, {Tube.get_index()}")
        logger.debug(f"helix.modelaxi: {helix.modelaxi}")
        for n, pitch in zip(helix.modelaxi.turns, helix.modelaxi.pitch):
            Tube.set_pitch(pitch * 1.0e-3)
            Tube.set_nturn(n)

        Tubes.append(Tube)
        tmp = BMagnet(helix, material, debug)
        for item in tmp:
            Helices.append(item)
        index += Tube.get_n_elem()

    logger.debug(f"HMagnet: {struct.name} Tubes: {len(Tubes)} Helices: {len(Helices)}")
    return (Tubes, Helices, OHelices)


def BMagnet(
    struct: Any,
    material: dict,
    debug: bool = False,
) -> Any:
    """
    Build a MagnetTools Bitter-magnet representation of a coil stack.

    Each axial turn group in *struct* is converted to a
    :class:`mt.BitterMagnet` element, with the magnettools conventions:
    ``Filling_Factor = 1/n`` (n turns in the section) and the current
    density for 1 A, ``j = n / (r1 ln(r2/r1) dz)`` [A/m2], lengths in m.

    :param struct: CAD geometry object for the Bitter coil
        (e.g. a ``python_magnetgeo.Bitter`` instance), dimensions in mm.
    :param material: Physical properties dict; must contain
        ``'ElectricalConductivity'`` (S/m).
    :param debug: Enable debug output.
    :return: ``mt.VectorOfBitters`` containing one element per turn group.
    """

    BMagnets = mt.VectorOfBitters()

    rho = 1 / material["ElectricalConductivity"]

    r1 = struct.r[0] * 1.0e-3
    r2 = struct.r[1] * 1.0e-3
    z = -struct.modelaxi.h * 1.0e-3

    for n, pitch in zip(struct.modelaxi.turns, struct.modelaxi.pitch):
        dz = n * pitch * 1.0e-3
        f = 1 / float(n)
        j = n / (r1 * math.log(r2 / r1) * dz)
        z_offset = z + dz / 2.0
        BMagnets.append(mt.BitterMagnet(r2, r1, dz, j, z_offset, f, rho))

        z += dz

    logger.debug(f"BMagnet: {struct.name}, {len(BMagnets)}")
    return BMagnets


def _struct_nturns(struct: Any) -> int:
    """Number of turns of an HTS insert: two pancakes of n tapes per double pancake."""
    return sum(2 * dp.pancake.n for dp in struct.dblpancakes)


def UMagnet(supra: Any, nturns: int | None = None, debug: bool = False) -> Any:
    """
    Build a single MagnetTools uniform-magnet representation of a supra coil.

    The entire coil is collapsed into one :class:`mt.UnifMagnet` element,
    with the magnettools conventions: lengths in m,
    ``Filling_Factor = 1/N`` and the current density for 1 A, ``j = N / S``
    [A/m2], S being the cross section of the winding.

    :param supra: ``python_magnetgeo.Supra`` instance, dimensions in mm.
    :param nturns: Number of turns N; default ``supra.get_Nturns()``
        (pass it for a Supra with an HTS struct, where python_magnetgeo
        returns -1).
    :param debug: Enable debug output.
    :return: A single :class:`mt.UnifMagnet` instance.
    """
    n = supra.get_Nturns() if nturns is None else nturns
    if n <= 0:
        raise ValueError(f"Supra {supra.name}: invalid number of turns {n}")

    r_int, r_ext = supra.r[0] * 1.0e-3, supra.r[1] * 1.0e-3
    z_inf, z_sup = supra.z[0] * 1.0e-3, supra.z[1] * 1.0e-3
    height = z_sup - z_inf
    j = n / ((r_ext - r_int) * height)

    logger.debug(f"UMagnet: {supra.name}, N={n}")
    return mt.UnifMagnet(r_ext, r_int, height, j, (z_inf + z_sup) / 2.0, 1.0 / n, 0.0)


def UMagnets(
    struct: Any,
    detail: Any,
    z_offset: float = 0.0,
    debug: bool = False,
) -> Any:
    """
    Build a stack of MagnetTools uniform-magnet elements for a supra insert.

    The granularity of the decomposition is controlled by *detail*:

    * ``DetailLevel.DBLPANCAKE`` — one :class:`mt.UnifMagnet` per double pancake.
    * ``DetailLevel.PANCAKE``    — one :class:`mt.UnifMagnet` per pancake.
    * ``DetailLevel.TAPE``       — one :class:`mt.UnifMagnet` per tape.

    Every element follows the magnettools conventions: lengths in m,
    ``Filling_Factor = 1/turns in the element`` and the current density for
    1 A, ``j = turns / S`` [A/m2]. Double pancakes and pancakes use the
    radii of their own pancake.

    :param struct: ``python_magnetgeo.SupraStructure.HTSInsert`` instance,
        dimensions in mm.
    :param detail: ``python_magnetgeo.enums.DetailLevel`` (or its value).
    :param z_offset: Axial position of the insert centre [mm], added to every
        element (``HTSInsert.fromcfg`` centres the insert on z = 0).
    :param debug: Enable debug output.
    :return: ``mt.VectorOfUnifs`` containing one element per sub-unit.
    :raises ValueError: For ``DetailLevel.NONE`` (use :func:`UMagnet`) or an
        unknown level.
    """
    from python_magnetgeo.enums import DetailLevel

    detail = DetailLevel(detail)
    if detail not in (DetailLevel.DBLPANCAKE, DetailLevel.PANCAKE, DetailLevel.TAPE):
        raise ValueError(f"UMagnets: unsupported detail level {detail} (use UMagnet for NONE)")

    rho = 0.0
    umagnets = mt.VectorOfUnifs()

    for dp in struct.dblpancakes:
        n = dp.pancake.n
        h = dp.getH() * 1.0e-3
        zm = (dp.getZ0() + z_offset) * 1.0e-3
        r_int, r_ext = dp.getR0() * 1.0e-3, dp.getR1() * 1.0e-3
        h_p = dp.pancake.getH() * 1.0e-3
        # centres of the two pancakes of the double pancake
        z_pancakes = (zm - h / 2.0 + h_p / 2.0, zm + h / 2.0 - h_p / 2.0)

        if detail == DetailLevel.DBLPANCAKE:
            j = 2 * n / ((r_ext - r_int) * h)
            umagnets.append(mt.UnifMagnet(r_ext, r_int, h, j, zm, 1.0 / (2 * n), rho))

        elif detail == DetailLevel.PANCAKE:
            j = n / ((r_ext - r_int) * h_p)
            for zc in z_pancakes:
                umagnets.append(mt.UnifMagnet(r_ext, r_int, h_p, j, zc, 1.0 / n, rho))

        else:  # TAPE: one turn per element
            w = dp.pancake.tape.w * 1.0e-3
            h_t = dp.pancake.tape.h * 1.0e-3
            j = 1.0 / (w * h_t)
            for zc in z_pancakes:
                for ri in dp.pancake.getR():
                    ri = ri * 1.0e-3
                    umagnets.append(mt.UnifMagnet(ri + w, ri, h_t, j, zc, 1.0, rho))

    logger.debug(f"UMagnets: {struct.name}, {len(umagnets)}")
    return umagnets


def magnet_setup(
    MyEnv: appenv,
    confdata: dict,
    debug: bool = False,
) -> tuple[Any, Any, Any, Any, Any, Any]:
    """
    Build MagnetTools data structures for a single magnet.

    Dispatches to :func:`HMagnet`, :func:`BMagnet`, or :func:`UMagnet` /
    :func:`UMagnets` depending on the keys present in *confdata*
    (``'Helix'``, ``'Bitter'``, or ``'Supra'``).

    :param MyEnv: Application environment (provides search paths).
    :param confdata: Magnet configuration dict.  Must contain a ``'geom'``
        key and at least one of ``'Helix'``, ``'Bitter'``, ``'Supra'``.
    :param debug: Enable debug output.
    :return: Tuple ``(Tubes, Helices, OHelices, BMagnets, UMagnets, Shims)``
        as ``(VectorOfTubes, VectorOfBitters, VectorOfBitters,
        VectorOfBitters, VectorOfUnifs, VectorOfShims)``.
    """
    import python_magnetgeo as pmg
    from python_magnetgeo.Bitters import Bitters
    from python_magnetgeo.Insert import Insert
    from python_magnetgeo.Supras import Supras
    from python_magnetgeo.utils import getObject

    # Register YAML constructors for lazy loading
    pmg.verify_class_registration()

    # print("magnet_setup", "debug=", debug)

    yamlfile = confdata["geom"]
    logger.debug(f"ana.magnet_setup: {yamlfile}, pwd={os.getcwd()}")

    Tubes = mt.VectorOfTubes()
    Helices = mt.VectorOfBitters()
    OHelices = mt.VectorOfBitters()
    umagnets = mt.VectorOfUnifs()  # not UMagnets: would hide the UMagnets() helper
    BMagnets = mt.VectorOfBitters()
    Shims = mt.VectorOfShims()

    # instead load ymafile and get object -- see hifimagnet-projects/HL-41/yaml-to-bmap.py
    cad = None
    with MyOpen(yamlfile, "r", paths=search_paths(MyEnv, "geom")) as cfgdata:
        cad = getObject(cfgdata.name)

    # print(f"magnet: {cad}, type={type(cad)}={type(cad)} debug={debug}")
    logger.debug(f"magnet: {cad}, type={type(cad)}={type(cad)} debug={debug}")
    logger.debug(f"magnet.geom: {yamlfile}")
    if isinstance(cad, Insert):
        tmp = HMagnet(MyEnv, cad, confdata, debug)
        for item in tmp[0]:
            Tubes.append(item)
        for item in tmp[1]:
            Helices.append(item)
        for item in tmp[2]:
            OHelices.append(item)
    elif isinstance(cad, Bitters):
        if len(cad.magnets) != len(confdata["Bitter"]):
            raise ValueError(
                f"{cad.name}: {len(cad.magnets)} Bitters in the geometry, "
                f"{len(confdata['Bitter'])} in the configuration"
            )
        for smagnet, smagnet_data in zip(cad.magnets, confdata["Bitter"], strict=True):
            material = smagnet_data["material"]
            tmp = BMagnet(smagnet, material, debug)
            for item in tmp:
                BMagnets.append(item)
    elif isinstance(cad, Supras):
        from python_magnetgeo.enums import DetailLevel
        from python_magnetgeo.SupraStructure import HTSInsert

        for smagnet in cad.magnets:
            # HTSInsert.fromcfg centres the insert on z = 0: keep the Supra's own centre
            z_centre = (smagnet.z[0] + smagnet.z[1]) / 2.0
            hts = None
            if smagnet.struct:
                path = findfile(smagnet.struct, paths=search_paths(MyEnv, "geom"))
                hts = HTSInsert.fromcfg(str(path))
            if smagnet.detail == DetailLevel.NONE:
                # Supra.get_Nturns() returns -1 for a Supra with a struct
                nturns = _struct_nturns(hts) if hts is not None else None
                umagnets.append(UMagnet(smagnet, nturns, debug))
            else:
                if hts is None:
                    raise ValueError(
                        f"Supra {smagnet.name}: detail={smagnet.detail} needs an HTS struct"
                    )
                for item in UMagnets(hts, smagnet.detail, z_centre, debug):
                    umagnets.append(item)
    else:
        raise Exception(f"setup: {cad.name} unexpected cad type {str(type(cad))}")

    # Bstacks = mt.VectorOfStacks()
    # print("Helices:", len(Tubes))
    if len(BMagnets) != 0:
        Bstacks = mt.create_Bstack(BMagnets)
        # print("Bstacks:", len(Bstacks))
    if len(umagnets) != 0:
        Ustacks = mt.create_Ustack(umagnets)
        # print("UStacks:", len(Ustacks))
    # print("\n")

    return (Tubes, Helices, OHelices, BMagnets, umagnets, Shims)


def assembly_setup(
    MyEnv: appenv,
    confdata: dict,
    debug: bool = False,
) -> tuple[Any, Any, Any, Any, Any, Any]:
    """
    Build MagnetTools data structures for a multi-magnet site.

    Iterates over every magnet listed in ``confdata['magnets']`` and
    delegates to :func:`magnet_setup`, then merges results.

    :param MyEnv: Application environment (provides search paths).
    :param confdata: Site configuration dict containing a ``'magnets'`` list
        of per-magnet configuration dicts.
    :param debug: Enable debug output.
    :return: Tuple ``(Tubes, Helices, OHelices, BMagnets, UMagnets, Shims)``
        as ``(VectorOfTubes, VectorOfBitters, VectorOfBitters,
        VectorOfBitters, VectorOfUnifs, VectorOfShims)``.
    """
    logger.debug(f"assembly_setup: confdata={confdata}")
    logger.info(
        f"assembly_setup: confdata[magnets]={[magnet['geom'] for magnet in confdata['magnets']]}"
    )

    Tubes = mt.VectorOfTubes()
    Helices = mt.VectorOfBitters()
    OHelices = mt.VectorOfBitters()
    umagnets = mt.VectorOfUnifs()  # not UMagnets: would hide the UMagnets() helper
    BMagnets = mt.VectorOfBitters()
    Shims = mt.VectorOfShims()

    """
    print(
        f"assembly_setup: {confdata['name']} with {len(confdata['magnets'])} magnets, debug={debug}"
    )
    print(f"assembly_setup: confdata={confdata.keys()}")
    for magnet in confdata["magnets"]:
        print(f"magnet: {magnet.keys()}")
        print(f"magnet: {magnet}, type={type(magnet)}={type(magnet)} debug={debug}")
    """

    for magnet in confdata["magnets"]:
        logger.info(f"magnet: {magnet['geom']}, debug={debug}")
        tmp = magnet_setup(MyEnv, magnet, debug)

        # pack magnets: a magnet's Tube indices start at 0 in its own Helices,
        # shift them to the helices already collected
        offset = len(Helices)
        for item in tmp[0]:
            item.set_index(item.get_index() + offset)
            Tubes.append(item)
        for item in tmp[1]:
            Helices.append(item)
        for item in tmp[2]:
            OHelices.append(item)
        for item in tmp[3]:
            BMagnets.append(item)
        for item in tmp[4]:
            umagnets.append(item)
        for item in tmp[5]:
            Shims.append(item)

    # Bstacks = mt.VectorOfStacks()
    logger.info(f"Helices: {len(Tubes)}")
    if len(BMagnets) != 0:
        Bstacks = mt.create_Bstack(BMagnets)
        logger.info(f"Bstacks: {len(Bstacks)}")
    if len(umagnets) != 0:
        Ustacks = mt.create_Ustack(umagnets)
        logger.info(f"UStacks: {len(Ustacks)}")

    return (Tubes, Helices, OHelices, BMagnets, umagnets, Shims)


def setup(
    MyEnv: appenv,
    args: Any,
    confdata: dict,
    jsonfile: str,
    session: Any | None = None,
) -> tuple[Any, Any, Any, Any, Any, Any]:
    """
    Entry-point for the MagnetTools setup workflow.

    Changes to the working directory specified by *args.wd* (if set), then
    delegates to :func:`magnet_setup` or :func:`assembly_setup` depending on
    whether *confdata* describes a single magnet (has ``'geom'`` key) or a
    multi-magnet site.

    :param MyEnv: Application environment (provides search paths and repos).
    :param args: CLI arguments namespace.  Used fields: ``wd``, ``debug``,
        ``verbose``.
    :param confdata: Magnet or site configuration dict.
    :param jsonfile: Base name of the output JSON file (used for logging).
    :param session: Optional database session.
    :return: Tuple ``(Tubes, Helices, OHelices, BMagnets, UMagnets, Shims)``
        from the underlying setup call.
    """
    logger.info(f"ana/main: {os.getcwd()}")
    default_pathes = {
        "geom": MyEnv.yaml_repo,
        "cad": MyEnv.cad_repo,
        "mesh": MyEnv.mesh_repo,
    }

    # loadconfig
    AppCfg = loadconfig()

    # Get current dir
    cwd = os.getcwd()
    if args.wd:
        os.chdir(args.wd)

    if "geom" in confdata:
        print(f"Load a magnet {jsonfile}, debug: {args.debug}")
        return magnet_setup(MyEnv, confdata, args.debug or args.verbose)
    else:
        print(f"Load an assembly {confdata['name']}, debug: {args.debug}")
        # print("confdata:", confdata)

        # why do I need that???
        # would be better to do that when creating an assembly in db
        if not findfile(f"{confdata['name']}.yaml", paths=search_paths(MyEnv, "geom")):
            from python_magnetgeo.Assembly import Assembly

            with open(f"{confdata['name']}.yaml", "x") as out:
                out.write(f"!<{Assembly.yaml_tag}>\n")
                yaml.dump(confdata, out)
        return assembly_setup(MyEnv, confdata, args.debug or args.verbose)

    return 1


def main(argv: list[str] | None = None) -> int:
    """
    CLI entry-point for the ``ana`` command.

    Parses command-line arguments, loads the magnet / site configuration, and
    calls :func:`setup` to produce the MagnetTools data structures.

    :param argv: Command-line arguments; default ``sys.argv[1:]``.
    :return: Exit code (``0`` on success).
    """
    # Manage Options
    parser = argparse.ArgumentParser(
        description="Create template json model files for Feelpp/HiFiMagnet simu"
    )
    parser.add_argument(
        "--datafile", help="input data file (ex. HL-34-data.json)", default=None
    )
    parser.add_argument("--wd", help="set a working directory", type=str, default="")
    # --magnet / --assembly need the magnetdb server (load_object_from_db): hidden
    # until that path comes back
    parser.add_argument("--magnet", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--assembly", default=None, help=argparse.SUPPRESS)
    parser.add_argument(
        "--msite", dest="assembly", default=None, help=argparse.SUPPRESS
    )  # deprecated alias — keep for one release cycle, then remove

    parser.add_argument("--debug", help="activate debug", action="store_true")
    parser.add_argument("--verbose", help="activate verbose", action="store_true")
    args = parser.parse_args(argv)

    if args.debug:
        print(f"Arguments: {vars(args)}")

    if args.magnet is not None or args.assembly is not None:
        parser.error("--magnet / --assembly need the magnetdb server: use --datafile")
    if args.datafile is None:
        parser.error("--datafile is required")

    # load appenv
    MyEnv = appenv()
    if args.debug:
        print(MyEnv.template_path())

    # Get Object
    confdata = load_object(MyEnv, args.datafile, args.debug)
    jsonfile = args.datafile.replace("-data.json", "")

    # if args.magnet != None:
    #     confdata = load_object_from_db(MyEnv, "magnet", args.magnet, args.debug)
    #     jsonfile = args.magnet

    # if args.assembly != None:
    #     confdata = load_object_from_db(MyEnv, "assembly", args.assembly, args.debug)
    #     jsonfile = args.assembly

    setup(MyEnv, args, confdata, jsonfile)
    return 0


if __name__ == "__main__":
    sys.exit(main())  # pragma: no cover
