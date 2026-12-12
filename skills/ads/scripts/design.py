"""Inspect or edit a selected ADS schematic via the official Design Environment SDK."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys


@contextmanager
def selected_workspace(de, requested):
    if not requested.is_dir():
        raise ValueError('expected an existing workspace')
    if de.workspace_is_open():
        workspace = de.active_workspace()
        if Path(workspace.path).resolve(strict=True) != requested:
            raise ValueError('active workspace differs from requested workspace')
        yield workspace
    elif de.is_pde_app():
        raise ValueError('open the requested workspace in the selected GUI first')
    else:
        cwd = os.getcwd()
        try:
            workspace = de.open_workspace(requested)
            try:
                if Path(workspace.path).resolve(strict=True) != requested:
                    raise ValueError('unexpected workspace')
                yield workspace
            finally:
                workspace.close()
        finally:
            os.chdir(cwd)


def guard_library(library, root, allowed=None):
    path = Path(library.path).resolve(strict=True)
    if not path.is_dir() or not library.is_writable:
        raise ValueError('target library is not writable')
    if allowed is not None:
        if path != allowed:
            raise ValueError('target library differs from explicit physical path')
    elif root not in path.parents:
        raise ValueError('external library: explicitly authorize its physical path before writing')
    return path


def plan_changes(design, edits):
    if not isinstance(edits, list) or not edits:
        raise ValueError('provide a nonempty array of edits')
    plan, keys = [], set()
    for edit in edits:
        name, param, old, new = (edit[key] for key in ('instance','parameter','expect','value'))
        if not all(isinstance(s,str) for s in (name,param,old,new)) or not name or not param or not new:
            raise ValueError('expected named instance, parameter and string values')
        if (name,param) in keys:
            raise ValueError('duplicate edit')
        keys.add((name,param))
        item = design.get_instance(name)
        if item.parameters[param].value != old:
            raise ValueError('parameter readback changed: {}.{}'.format(name,param))
        plan.append((item, param, old, new))
    return plan


def apply_changes(db, design, edits):
    plan = plan_changes(design, edits)
    with db.Transaction(design) as transaction:
        for item, param, old, new in plan:
            if item.parameters[param].value != old:
                raise RuntimeError('parameter changed during transaction')
            item.parameters[param].value = new
            item.invoke_item_parameter_changed_callback(param)
        if any(item.parameters[p].value != new for item,p,_,new in plan):
            raise RuntimeError('final readback failed')
        transaction.commit()
    try:
        design.save_design()
    except Exception as error:
        raise RuntimeError('committed in memory; save uncertain, inspect before retry') from error


def execute(workspace, cellview, action, instance=None, parameter=None, expect=None,
            value=None, output=None, edits=None, allow_library=None):
    # Resolve caller paths before loading the SDK: opening a workspace changes cwd.
    root = Path(workspace).resolve(strict=True)
    destination = Path(output).absolute() if output else None
    allowed = Path(allow_library).resolve(strict=True) if allow_library else None
    parts = cellview.split(':')
    if len(parts) != 3 or not all(parts) or parts[2] != 'schematic':
        raise ValueError('specify library:cell:schematic')
    if action not in ('read','set','inspect','plan','apply','netlist'):
        raise ValueError('unknown action')
    if action == 'set':
        edits = [dict(instance=instance, parameter=parameter, expect=expect, value=value)]
    writing = action in ('set','apply')
    from keysight.ads import de
    from keysight.ads.de import db_uu as db
    with selected_workspace(de, root) as ws:
        library = ws.libraries[parts[0]]
        physical = Path(library.path).resolve(strict=True)
        if writing:
            guard_library(library, root, allowed)
        design = db.open_design(cellview, db.DesignMode.APPEND if writing else db.DesignMode.READ_ONLY)
        if (design.lib_name,design.cell_name,design.view_name) != tuple(parts) or Path(design.library.path).resolve(strict=True) != physical:
            raise ValueError('unexpected cellview or physical library')
        report = dict(workspace=str(root), cellview=cellview, resolved_library=str(physical),
                      pid=os.getpid(), in_gui=de.is_pde_app(), ads_build=de.product_version().strip(), action=action)
        if action == 'inspect':
            report['writable'] = bool(library.is_writable)
            report['external_library'] = root not in physical.parents
            report['instances'] = {i.name: list(i.parameters.keys()) for i in design.instances}
        elif action == 'netlist':
            if destination is None:
                raise ValueError('specify an output')
            text = design.generate_netlist()
            if not text.strip():
                raise RuntimeError('empty netlist')
            with destination.open('x',encoding='utf-8') as stream:
                stream.write(text)
            report['netlist'] = str(destination)
        elif action == 'read':
            before = design.get_instance(instance).parameters[parameter].value
            report.update(instance=instance, parameter=parameter, before=before, value=before)
        elif action == 'plan':
            plan_changes(design, edits)
            report.update(edits=edits, external_library=root not in physical.parents, saved=False)
        else:
            if guard_library(design.library, root, allowed) != physical:
                raise RuntimeError('library mapping changed')
            apply_changes(db, design, edits)
            report.update(edits=edits, saved=True, reopened=False)
            if action == 'set':
                report.update(instance=instance, parameter=parameter, before=expect, value=value)
    if writing and not de.workspace_is_open():
        with selected_workspace(de, root) as reopened:
            check = db.open_design(cellview, db.DesignMode.READ_ONLY)
            if Path(check.library.path).resolve(strict=True) != physical:
                raise RuntimeError('post-save library mismatch')
            for edit in edits:
                if check.get_instance(edit['instance']).parameters[edit['parameter']].value != edit['value']:
                    raise RuntimeError('post-save readback failed; inspect before retry')
            report['reopened'] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', required=True)
    parser.add_argument('--cellview', required=True)
    parser.add_argument('--allow-library', help='explicit physical write target outside a copy')
    parser.add_argument('--headless', action='store_true')
    commands = parser.add_subparsers(dest='action')
    commands.add_parser('inspect')
    for name in ('read','set'):
        p = commands.add_parser(name)
        p.add_argument('--instance',required=True)
        p.add_argument('--parameter',required=True)
        if name == 'set':
            p.add_argument('--expect',required=True)
            p.add_argument('--value',required=True)
    for name in ('plan','apply'):
        commands.add_parser(name).add_argument('--edits',type=Path,required=True)
    commands.add_parser('netlist').add_argument('--output',required=True)
    args = parser.parse_args()
    if not args.action:
        parser.error('choose an action')
    if args.headless:
        if sys.platform != 'linux':
            parser.error('headless requires a qualified Linux build')
        os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QPA_OFFSCREEN_NO_GLX='1', DISPLAY='invalid-no-x-server')
        for key in ('XAUTHORITY','WAYLAND_DISPLAY'):
            os.environ.pop(key,None)
    del args.headless
    if hasattr(args,'edits'):
        args.edits = json.loads(args.edits.read_text(encoding='utf-8'))
    print('ADS_DESIGN=' + json.dumps(execute(**vars(args)), sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except (ImportError,KeyError,OSError,RuntimeError,ValueError,TypeError) as error:
        sys.exit('ADS design: {}'.format(error))
