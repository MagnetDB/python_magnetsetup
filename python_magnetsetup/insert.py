import copy
import json

from .file_utils import MyOpen, findfile, search_paths

# Use lazy loading pattern for python_magnetgeo
# from python_magnetgeo.Insert import Insert
from .flatten import flatten
from .jsonmodel import (
    create_bcs_insert,
    create_materials_insert,
    create_models_insert,
    create_params_csvfiles_insert,
    create_params_insert,
)
from .logging_config import get_logger
from .utils import NMerge

logger = get_logger(__name__)



# MyEnv: Union[Type[appenv]|None]
def Insert_simfile(
    MyEnv, confdata: dict, cad, addAir: bool = False, debug: bool = False
):

    print(f"Insert_simfile: cad={cad.name}")

    files = []

    # TODO: get xao and brep if they exist, otherwise go on
    # TODO: add suffix _Air if needed ??
    try:
        xaofile = cad.name + ".xao"
        if addAir:
            xaofile = cad.name + "_withAir.xao"
        f = findfile(xaofile, paths=search_paths(MyEnv, "cad"))
        files.append(f)

        brepfile = cad.name + ".brep"
        if addAir:
            brepfile = cad.name + "_withAir.brep"
        f = findfile(brepfile, paths=search_paths(MyEnv, "cad"))
        files.append(f)
    except:
        pass

    for helix in cad.helices:
        with MyOpen(helix.name + ".yaml", "r", paths=search_paths(MyEnv, "geom")) as f:
            files.append(f.name)

        # TODO: get xao and brep if they exist otherwise _salome.data
        xaofile = helix.name + ".xao"
        f = findfile(xaofile, paths=search_paths(MyEnv, "cad"))
        files.append(f)

        brepfile = helix.name + ".brep"
        f = findfile(brepfile, paths=search_paths(MyEnv, "cad"))
        files.append(f)

        # TODO: get _salome.data if they exist otherwise ??
        if helix.model3d.with_shapes:
            with MyOpen(
                helix.name + "_cut_with_shapes_salome.dat",
                "r",
                paths=search_paths(MyEnv, "geom"),
            ) as fcut:
                files.append(fcut.name)
            with MyOpen(
                helix.shape.profile, "r", paths=search_paths(MyEnv, "geom")
            ) as fshape:
                files.append(fshape.name)
        else:
            with MyOpen(
                helix.name + "_cut_salome.dat",
                "r",
                paths=search_paths(MyEnv, "geom"),
            ) as fcut:
                files.append(fcut.name)

    for ring in cad.rings:
        with MyOpen(ring.name + ".yaml", "r", paths=search_paths(MyEnv, "geom")) as f:
            files.append(f.name)

        xaofile = ring.name + ".xao"
        f = findfile(xaofile, paths=search_paths(MyEnv, "cad"))
        files.append(f)

        brepfile = ring.name + ".brep"
        f = findfile(brepfile, paths=search_paths(MyEnv, "cad"))
        files.append(f)

    if cad.currentleads:
        for lead in cad.currentleads:
            with MyOpen(
                lead.name + ".yaml", "r", paths=search_paths(MyEnv, "geom")
            ) as f:
                files.append(f.name)

            xaofile = lead.name + ".xao"
            f = findfile(xaofile, paths=search_paths(MyEnv, "cad"))
            files.append(f)

            brepfile = lead.name + ".brep"
            f = findfile(brepfile, paths=search_paths(MyEnv, "cad"))
            files.append(f)

    return files


# MyEnv: Type[config.appenv]
def Insert_setup(
    MyEnv,
    mname: str,
    confdata: dict,
    cad,
    method_data: list,
    templates: dict,
    current: float = 31.0e3,
    debug: bool = False,
):

    print(f"Insert_setup: mname={mname}, cad={cad.name}")

    part_thermic = []
    part_electric = []
    part_conductors = []
    part_mat_conductors = []
    part_insulators = []
    part_mat_insulators = []
    index_Helices = []
    index_Helices_e = []
    index_Insulators = []

    boundary_meca = []
    boundary_maxwell = []
    boundary_electric = []

    gdata = cad.get_params(MyEnv.yaml_repo)
    (NHelices, NRings, NChannels, Nsections, R1, R2, Dh, Sh, Zh) = gdata

    Zmax = 0
    for i, z in enumerate(Zh):
        Zmax = max(Zmax, max(z))

    print(
        f"Insert: {cad.name}, NHelices={NHelices}, NRings={NRings}, NChannels={NChannels}"
    )

    pitch_h = []
    turns_h = []

    prefix = ""
    if mname:
        prefix = f"{mname}_"

    for i, helix in enumerate(cad.helices):
        part_helix = []
        pitch_h.append(helix.modelaxi.pitch)
        turns_h.append(helix.modelaxi.turns)

        if method_data[2] == "Axi":
            part_insulator = []
            part_insulator.append(f"{prefix}H{i+1}_Cu{0}")
            part_insulator.append(f"{prefix}H{i+1}_Cu{Nsections[i] + 1}")
            part_mat_insulators.append(part_insulator)

            part_conductors.append(f"Conductor_{prefix}H{i+1}")
            part_insulators.append(f"Insulator_{prefix}H{i+1}")
            for j in range(1, Nsections[i] + 1):
                part_helix.append(f"{prefix}H{i+1}_Cu{j}")
            for j in range(Nsections[i]):
                index_Helices.append([f"0:{Nsections[i]+2}"])
                index_Helices_e.append([f"1:{Nsections[i]+1}"])
            part_mat_conductors.append(part_helix)
        else:
            part_electric.append(f"{prefix}H{i+1}")
            if "th" in method_data[3]:
                part_thermic.append(f"{prefix}H{i+1}")

            (insulator_name, insulator_number) = helix.insulators()
            insulator_name = f"{prefix}{insulator_name}"
            index_Insulators.append((insulator_name, insulator_number))
            if "th" in method_data[3]:
                part_thermic.append(insulator_name)

    if method_data[2] == "Axi":
        part_electric = part_electric + flatten(part_mat_conductors)
        if "th" in method_data[3]:
            part_thermic = (
                part_thermic + part_electric + list(flatten(part_mat_insulators))
            )

    for i in range(NRings):
        if "th" in method_data[3]:
            part_thermic.append(f"{prefix}R{i+1}")

        if method_data[2] == "3D":
            part_electric.append(f"{prefix}R{i+1}")
        else:
            part_mat_insulators.append([f"{prefix}R{i+1}"])
            part_insulators.append(f"{prefix}R{i+1}")

    # Add currentLeads
    if method_data[2] == "3D":
        if cad.CurrentLeads:
            if "th" in method_data[3]:
                part_thermic.append(f"{prefix}iL1")
                part_thermic.append(f"{prefix}oL2")
            part_electric.append(f"{prefix}iL1")
            part_electric.append(f"{prefix}oL2")
            boundary_electric.append([f"{prefix}Inner1_LV0", f"{prefix}iL1", "0"])
            boundary_electric.append([f"{prefix}OuterL2_LV0", f"{prefix}oL2", "V0:V0"])

            if "el" in method_data[3] and method_data[3] != "thelec":
                boundary_meca.append(f"{prefix}Inner1_LV0")
                boundary_meca.append(f"{prefix}OuterL2_LV0")

            if "mag" in method_data[3]:
                boundary_maxwell.append("InfV00")
                boundary_maxwell.append("InfV01")
        else:
            boundary_electric.append([f"{prefix}H1_V0", "H1", "0"])
            boundary_electric.append(
                [f"{prefix}H{NHelices}_V0", f"{prefix}H{NHelices}", "V0:V0"]
            )

        if "mag" in method_data[3]:
            boundary_maxwell.append("InfV1")
            boundary_maxwell.append("InfR1")

    else:
        boundary_meca.append(f"{prefix}H1_BP")
        boundary_meca.append(f"{prefix}H{NRings + 1}_BP")

        if "mag" in method_data[3]:
            boundary_maxwell.append("ZAxis")
            boundary_maxwell.append("Infty")

    if "el" in method_data[3] and method_data[3] != "thelec":
        for i in range(1, NRings + 1):
            if i % 2 == 1:
                boundary_meca.append(f"{prefix}R{i}_BP")
            else:
                boundary_meca.append(f"{prefix}R{i}_HP")

        logger.debug("insert part_electric: %s", part_electric)
        logger.debug("insert part_thermic: %s", part_thermic)
        logger.debug("insert part_insulators: %s", part_insulators)
        logger.debug("insert part_mat_insulators: %s", part_mat_insulators)
        logger.debug("insert part_conductors: %s", part_conductors)
        logger.debug("insert part_mat_conductors: %s", part_mat_conductors)

    # params section
    ngdata = (NHelices, NRings, NChannels, Nsections, R1, R2, Dh, Sh, Zh, turns_h)
    params_data = create_params_insert(mname, ngdata, method_data, debug)
    if "Z" in method_data[4]:
        params_csv_files = create_params_csvfiles_insert(
            mname, ngdata, method_data, debug
        )
        for key, value in params_csv_files.items():
            # print(f"save {key}.csv")
            value.to_csv(f"{key}.csv", index=False)  # with index, add index=True
    ngdata = ()

    # bcs section
    ngdata = (mname, NHelices, NRings, NChannels, Nsections, R1, R2, Dh, Sh, Zh)
    bcs_data = create_bcs_insert(
        boundary_meca,
        boundary_maxwell,
        boundary_electric,
        ngdata,
        confdata,
        templates,
        method_data,
        debug,
    )  # merge all bcs dict
    ngdata = ()
    # print(f'bcs_data({mname}): {bcs_data}')

    # build dict from geom for templates
    # TODO fix initfile name (see create_cfg for the name of output / see directory entry)
    # eg: $home/feel[ppdb]/$directory/cfpdes-heat.save

    mdict = {}
    NMerge(params_data, mdict, debug, "insert_setup params")
    NMerge(bcs_data, mdict, debug, "insert_setup bcs_data")
    # mdict = NMerge( NMerge(main_data, params_data), bcs_data, debug, "insert_setup mdict")

    # add power per magnet data: mdict = NMerge( mdict, {'power_ma    # add init data:
    iname = cad.name
    if prefix:
        iname = mname
    init_name = mname
    if not init_name:
        init_name = "Insert"
    init_temp_data = []
    init_temp_data.append(
        {
            "name": init_name,
            "prefix": prefix,
            "magnet_parts": copy.deepcopy(part_thermic),
        }
    )
    init_temp_dict = {"init_temp": init_temp_data}
    NMerge(init_temp_dict, mdict, debug, "insert_setup mdict")
    # print('insert_setup: add init_temp mdict[init_temp] = {mdict["init_temp"]}')
    # print(f'init_tem_data({mname}): {init_temp_data}')

    # add power per magnet data: mdict = NMerge( mdict, {'power_magnet': power_data}, debug, "bitter_setup mdict")
    power_data = []
    power_data.append(
        {"name": f"{mname}", "magnet_parts": copy.deepcopy(part_electric)}
    )
    power_dict = {"power_magnet": power_data}
    NMerge(power_dict, mdict, debug, "insert_setup mdict")
    # print(f'power_data({mname}): {power_data}')

    # add T per magnet data: mdict = NMerge( mdict, {'T_magnet': T_data}, debug, "bitter_setup mdict")
    T_data = []
    T_data.append({"name": f"{mname}", "magnet_parts": copy.deepcopy(part_thermic)})
    T_dict = {"T_magnet": T_data}
    NMerge(T_dict, mdict, debug, "insert_setup mdict")
    # print(f'T_data({mname}): {T_data}')

    main_data = {
        "part_thermic": part_thermic,
        "part_electric": part_electric,
        "part_insulators": part_insulators,
        "part_mat_insulators": part_mat_insulators,
        "part_conductors": part_conductors,
        "part_mat_conductors": part_mat_conductors,
        "index_V0": boundary_electric,
        "temperature_initfile": "tini.h5",
        "V_initfile": "Vini.h5",
    }
    NMerge(main_data, mdict, debug, "insert_setup params")

    # print("insert_setup: post-processing section")
    currentH_data = []
    powerH_data = []
    meanT_data = []
    Displ_data = []
    Stress_data = []
    VonMises_data = []

    from .units import convert_data, load_units

    unit_Length = method_data[5]  # "meter"
    units = load_units(unit_Length)
    # print(f"Rinf={R2[-1]}, Zinf={Zmax}")
    plotB_data = {
        "Rinf": convert_data(units, R2[-1], "Length"),
        "Zinf": convert_data(units, Zmax, "Length"),
    }

    # if method_data[3] != 'mag' and method_data[3] != 'mag_hcurl':
    if method_data[2] == "Axi":
        currentH_data.append({"part_electric": part_electric})
        for i in range(NHelices):
            meanT_data.append(
                {
                    "header": f"T_{prefix}H{i+1}",
                    "markers": {
                        "name": f"{prefix}H{i+1}_Cu%1%",
                        "index1": index_Helices[i],
                    },
                }
            )
            powerH_data.append(
                {
                    "header": f"Power_{prefix}H{i+1}",
                    "markers": {
                        "name": f"{prefix}H{i+1}_Cu%1%",
                        "index1": index_Helices_e[i],
                    },
                }
            )
            Displ_data.append(
                {
                    "header": f"Displ_{prefix}H{i+1}",
                    "markers": {
                        "name": f"{prefix}H{i+1}_Cu%1%",
                        "index1": index_Helices[i],
                    },
                }
            )
            Stress_data.append(
                {
                    "header": f"Stress_{prefix}H{i+1}",
                    "markers": {
                        "name": f"{prefix}H{i+1}_Cu%1%",
                        "index1": index_Helices[i],
                    },
                }
            )
            VonMises_data.append(
                {
                    "header": f"VonMises_{prefix}H{i+1}",
                    "markers": {
                        "name": f"{prefix}H{i+1}_Cu%1%",
                        "index1": index_Helices[i],
                    },
                }
            )

        for i in range(NRings):
            meanT_data.append(
                {"header": f"T_{prefix}R{i+1}", "markers": {"name": f"{prefix}R{i+1}"}}
            )

    else:
        for i in range(NHelices):
            powerH_data.append(
                {
                    "header": f"Power_{prefix}H{i+1}",
                    "markers": {"name": f"{prefix}H{i+1}_Cu"},
                }
            )
            meanT_data.append(
                {
                    "header": f"T_{prefix}H{i+1}",
                    "markers": {"name": f"{prefix}H{i+1}_Cu"},
                }
            )
            Displ_data.append(
                {
                    "header": f"Displ_{prefix}H{i+1}",
                    "markers": {"name": f"{prefix}H{i+1}_Cu"},
                }
            )
            Stress_data.append(
                {
                    "header": f"Stress_{prefix}H{i+1}",
                    "markers": {"name": f"{prefix}H{i+1}_Cu"},
                }
            )
            VonMises_data.append(
                {
                    "header": f"VonMises_{prefix}H{i+1}",
                    "markers": {"name": f"{prefix}H{i+1}_Cu"},
                }
            )

        if cad.CurrentLeads:
            print("insert: 3D currentH, powerH, meanT for leads")
            currentH_data.append(
                {
                    "header": f"Intensity_{prefix}iL1",
                    "markers": {"name:": f"{prefix}iL1_V0"},
                }
            )
            currentH_data.append(
                {
                    "header": f"Intensity_{prefix}oL2",
                    "markers": {"name:": f"{prefix}oL2_V0"},
                }
            )
            powerH_data.append(
                {"header": f"Power_{prefix}iL1", "markers": {"name": f"{prefix}iL1"}}
            )
            powerH_data.append(
                {"header": f"Power_{prefix}oL2", "markers": {"name": f"{prefix}oL2"}}
            )
            meanT_data.append(
                {"header": f"T_{prefix}iL1", "markers": {"name": f"{prefix}iL1"}}
            )
            meanT_data.append(
                {"header": f"T_{prefix}oL2", "markers": {"name": f"{prefix}oL2"}}
            )
        else:
            currentH_data.append(
                {
                    "header": f"Intensity_{prefix}H1",
                    "markers": {"name:": f"{prefix}H1_V0"},
                }
            )
            currentH_data.append(
                {
                    "header": f"Intensity_{prefix}H{NHelices}",
                    "markers": {"name:": f"{prefix}H{NHelices}_V0"},
                }
            )

        print(f"insert: 3D powerH for {NRings} rings")
        for i in range(NRings):
            powerH_data.append(
                {
                    "header": f"Power_{prefix}R{i+1}",
                    "markers": {"name": f"{prefix}R{i+1}"},
                }
            )
            meanT_data.append(
                {"header": f"T_{prefix}R{i+1}", "markers": {"name": f"{prefix}R{i+1}"}}
            )

    flux_data = []
    fluxZ_data = []
    """
    for i, z in enumerate(Zh):
        Zh[i] = convert_data(units, z, "Length")
        print(f"Zh[{i}]: {Zh[i]}")
    """
    for i in range(NChannels):
        markers = f'["{prefix}Channel{i}"]'
        filling_factor = 1

        if method_data[2] == "Axi":
            flux_data.append([i, filling_factor])

        # print(f"Zh[{i}]: {Zh[i]}")
        index_data = []
        for s in range(len(Zh[i]) - 1):
            """
            print(
                f"index_data: i={i}, Zh[{i}][{s}]={Zh[i][s]}, Zh[{i}][{s+1}]={Zh[i][s+1]}"
            )
            """
            index_data.append([s, Zh[i][s], Zh[i][s + 1]])

        data = {
            "prefix": f"{prefix}Channel{i}",
            "hw": f"hw_{prefix}Channel{i}",
            "Tw": f"Tw_{prefix}Channel{i}",
            "markers": markers,
            "index_h": [flux_data[-1]],
            "index_z": index_data,
        }
        fluxZ_data.append(data)

    suffix = ""
    if "H" in method_data[4]:
        suffix = "%1_1%"

    mpost = {
        "Power": currentH_data,
        "PowerH": powerH_data,
        "Current": currentH_data,
        "Flux": [
            {
                "prefix": f"{prefix}Channel%1_1%",
                "markers": f'["{prefix}Channel%1_1%"]',
                "hw": f"hw_{prefix}Channel{suffix}",
                "Tw": f"Tw_{prefix}Channel{suffix}",
                "dTw": f"dTw_{prefix}Channel{suffix}",
                "Zmin": f"Zmin_{prefix}Channel{suffix}",
                "Zmax": f"Zmax_{prefix}Channel{suffix}",
                "index_h": flux_data,
            }
        ],
        "T": meanT_data,
        "Displ": Displ_data,
        "Stress": Stress_data,
        "VonMises": VonMises_data,
    }

    if "Z" in method_data[4]:
        mpost["Flux"] = fluxZ_data

    # Channel faces are internal faces when the mesh has Air (magnetic models), and
    # Feel++ evaluates internal faces on one side only (internalfaces_evaluation
    # "one_side"): restrict the Flux statistics to the solid side.
    solid_markers = json.dumps(part_thermic)
    for flux in mpost["Flux"]:
        flux["solid_markers"] = solid_markers

    if "mag" in method_data[3] or "mqs" in method_data[3]:
        mpost["B"] = plotB_data

    # check mpost output
    # print(f"insert: mpost={mpost}")
    mmat = create_materials_insert(
        (mname,) + gdata,
        main_data,
        index_Insulators,
        confdata,
        templates,
        method_data,
        debug,
    )

    mmodels = {}
    for physic in templates["physic"]:
        mmodels[physic] = create_models_insert(
            prefix,
            main_data,
            confdata,
            templates,
            method_data,
            physic,
            debug,
        )

    # update U and hw, dTw param
    print(f"{iname}: Update U for I0={current}A")  # ?? mname
    # print(f"insert: mmat: {mmat}")
    # print(f"insert: mdict['Parameters']: {mdict['Parameters']}")
    I0 = current  # 31.e+3
    if method_data[2] == "Axi":
        import math

        params = params_data["Parameters"]
        for i in range(NHelices):
            pitch = pitch_h[i]
            turns = turns_h[i]
            mat = mmat[f"Conductor_{prefix}H{i+1}"]
            for j in range(Nsections[i]):
                marker = f"{prefix}H{i+1}_Cu{j+1}"
                item = {"name": f"U_{marker}", "value": "1"}
                index = params.index(item)
                # print(f"mat[{marker}]: {mat}")
                # print("U=", params[index], mat['sigma'], R1[i], pitch_h[j])
                if method_data[6]:
                    sigma = float(mat["sigma0"])
                else:
                    sigma = float(mat["sigma"])
                I_s = I0 * turns_h[i][j]
                j1 = I_s / (
                    math.log(R2[i] / R1[i])
                    * (R1[i] * 1.0e-3)
                    * (pitch[j] * 1.0e-3)
                    * turns[j]
                )
                U_s = 2 * math.pi * (R1[i] * 1.0e-3) * j1 / sigma
                # print("U=", params[index]['name'], R1[i], R2[i], pitch[j], turns[j], mat['sigma'], "U_s=", U_s, "j1=", j1)
                item = {"name": f"U_{marker}", "value": str(U_s)}
                params[index] = item

    return (mdict, mmat, mmodels, mpost)
