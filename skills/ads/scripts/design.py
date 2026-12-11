"""Read or edit an exact ADS schematic through the official Design Environment SDK."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys


@contextmanager
def selected_workspace(de, requested):
    requested = Path(requested).resolve(strict=True)
    if not requested.is_dir():
        raise ValueError("the target workspace must be an existing directory")

    if de.workspace_is_open():
        workspace = de.active_workspace()
        if Path(workspace.path).resolve() != requested:
            raise ValueError("the active ADS workspace differs from the requested workspace")
        yield workspace
    elif de.is_pde_app():
        raise ValueError("open the requested workspace in the selected ADS GUI first")
    else:
        workspace = de.open_workspace(requested)
        try:
            yield workspace
        finally:
            workspace.close()


def execute(workspace, cellview, action, instance=None, parameter=None, expect=None,
            value=None, output=None):
    """Use the active GUI workspace or open the requested workspace in automation mode."""
    from keysight.ads import de
    from keysight.ads.de import db_uu as db

    parts = cellview.split(":")
    if len(parts) != 3 or not all(parts):
        raise ValueError("specify an exact library:cell:view")
    if action not in ("read", "set", "netlist"):
        raise ValueError("unknown design action")
    if action == "set" and (expect is None or value is None):
        raise ValueError("set requires both the previous value and the new value")
    if action == "netlist" and output is None:
        raise ValueError("specify a new output path for the netlist")
    if action != "netlist" and (not instance or not parameter):
        raise ValueError("specify the instance and parameter names")

    with selected_workspace(de, workspace) as target:
        mode = db.DesignMode.APPEND if action == "set" else db.DesignMode.READ_ONLY
        design = db.open_design(cellview, mode)
        actual = (design.lib_name, design.cell_name, design.view_name)
        if tuple(parts) != actual:
            raise ValueError("ADS returned a different cellview")

        report = {
            "workspace": str(Path(target.path).resolve()),
            "cellview": ":".join(actual),
            "pid": os.getpid(),
            "in_gui": de.is_pde_app(),
            "ads_build": de.product_version().strip(),
            "action": action,
        }
        if action == "netlist":
            destination = Path(output).absolute()
            netlist = design.generate_netlist()
            if not netlist.strip():
                raise RuntimeError("ADS generated an empty netlist")
            with destination.open("x", encoding="utf-8") as stream:
                stream.write(netlist)
            report["netlist"] = str(destination)
        else:
            component = design.get_instance(instance)
            record = component.parameters[parameter]
            before = record.value
            report.update(instance=instance, parameter=parameter, before=before)
            if action == "set":
                if before != expect:
                    raise ValueError("parameter readback changed since inspection: {!r}".format(before))
                with db.Transaction(design) as transaction:
                    record.value = value
                    component.invoke_item_parameter_changed_callback(parameter)
                    if record.value != value:
                        raise RuntimeError("ADS did not retain the requested parameter value")
                    transaction.commit()
                design.save_design()
            report["value"] = record.value
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--cellview", required=True)
    parser.add_argument("--headless", action="store_true",
                        help="run a standalone Linux SDK process with Qt offscreen (ADS 2025 build 610)")
    commands = parser.add_subparsers(dest="action")
    read = commands.add_parser("read")
    edit = commands.add_parser("set")
    for command in (read, edit):
        command.add_argument("--instance", required=True)
        command.add_argument("--parameter", required=True)
    edit.add_argument("--expect", required=True)
    edit.add_argument("--value", required=True)
    export = commands.add_parser("netlist")
    export.add_argument("--output", required=True)
    args = parser.parse_args()
    if args.action is None:
        parser.error("choose read, set, or netlist")
    if args.headless:
        if sys.platform != "linux":
            parser.error("--headless is qualified for the Linux ADS SDK")
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["QT_QPA_OFFSCREEN_NO_GLX"] = "1"
        # Build 610 checks that DISPLAY is set before loading the SDK.
        os.environ["DISPLAY"] = "invalid-no-x-server"
        os.environ.pop("XAUTHORITY", None)
        os.environ.pop("WAYLAND_DISPLAY", None)
    del args.headless
    try:
        result = execute(**vars(args))
    except (ImportError, KeyError, OSError, RuntimeError, ValueError) as error:
        print("ADS design: {}".format(error), file=sys.stderr)
        return 1
    print("ADS_DESIGN=" + json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
