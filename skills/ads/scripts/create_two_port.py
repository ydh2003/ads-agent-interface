"""Create a disposable two-port ADS 2025 schematic for qualification."""

import argparse
from pathlib import Path

from keysight.ads import de
from keysight.ads.de import db_uu as db


CELLVIEW = "fixture_lib:TwoPort:schematic"


def create_fixture(path):
    if de.workspace_is_open():
        raise RuntimeError("use a new ADS automation process")
    if path.exists() or path.is_symlink():
        raise ValueError("choose a new workspace path")

    workspace = de.create_workspace(path)
    workspace.open()
    try:
        library_path = workspace.path / "fixture_lib"
        library = de.create_new_library("fixture_lib", library_path)
        workspace.add_library("fixture_lib", library_path, de.LibraryMode.NON_SHARED)
        library.setup_schematic_tech()
        design = db.create_schematic(CELLVIEW)

        design.add_instance("ads_rflib:R:symbol", (0, 0), name="Rseries")
        design.add_instance("ads_simulation:Term:symbol", (-3, 0), name="Term1", angle=90)
        design.add_instance("ads_simulation:Term:symbol", (4, 0), name="Term2", angle=-90)
        design.add_instance("ads_rflib:GROUND:symbol", (-3, 2), name="G1")
        design.add_instance("ads_rflib:GROUND:symbol", (4, -2), name="G2")
        design.add_wire([(-3, 0), (0, 0)])
        design.add_wire([(1, 0), (4, 0)])
        design.add_wire([(-3, 1), (-3, 2)])
        design.add_wire([(4, -1), (4, -2)])

        sweep = design.add_instance("ads_simulation:S_Param:symbol", (0, 3), name="SP1")
        for name, value in (("Start", "1 GHz"), ("Stop", "2 GHz"), ("Step", "0.5 GHz")):
            sweep.parameters[name].value = value
            sweep.invoke_item_parameter_changed_callback(name)
        design.save_design()
    finally:
        workspace.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    params = parser.parse_args()
    create_fixture(params.workspace.absolute())
