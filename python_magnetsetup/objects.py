import json
import os

from .config import appenv


def load_object(appenv: appenv, datafile: str, debug: bool = False):
    """
    Load object props
    """

    if appenv.yaml_repo:
        print(f"Look for {datafile} in {appenv.yaml_repo}")
    else:
        print(f"Look for {datafile} in workingdir {os.getcwd()}")

    with open(datafile) as cfgdata:
            confdata = json.load(cfgdata)
    return confdata


