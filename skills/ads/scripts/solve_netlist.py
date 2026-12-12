"""Stage and run a trusted ADS netlist, or inspect a previous attempt without rerunning it."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid


def staged_path(run_dir, relative_name):
    name = Path(relative_name)
    if name.anchor or not name.parts or '..' in name.parts or name.parts[0] == '.ads-run':
        raise ValueError('expected a relative path inside the run directory')
    path = run_dir
    for part in name.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError('unexpected link: {}'.format(path))
    return path


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1048576), b''):
            digest.update(chunk)
    return digest.hexdigest()


def write_status(evidence, report):
    temp = evidence / 'status.json.tmp'
    temp.write_text(json.dumps(report, indent=2, sort_keys=True)+'\n', encoding='utf-8')
    temp.replace(evidence / 'status.json')


def invoke(argv, directory, stdout_path, stderr_path, environment):
    with stdout_path.open('xb') as out, stderr_path.open('xb') as err:
        return subprocess.run(argv, cwd=str(directory), stdout=out, stderr=err, env=environment).returncode


def stage(source, run_dir, files):
    root = source.resolve(strict=True)
    run_dir.mkdir(mode=0o700)
    for name in files:
        src = staged_path(root, name)
        dst = staged_path(run_dir, name)
        if not src.is_file() or src.suffix.lower() == '.ds':
            raise ValueError('stage regular inputs only, not historical datasets')
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src.open('rb') as inp, dst.open('xb') as out:
            shutil.copyfileobj(inp, out)
        if file_sha256(dst) != file_sha256(src):
            raise ValueError('input changed while staging')


def inputs(root):
    hashes = {}
    for path in root.rglob('*'):
        if path.is_symlink() or path.suffix.lower() == '.ds':
            raise ValueError('unexpected link or existing dataset: {}'.format(path))
        if path.is_dir():
            continue
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError('only private regular input files are supported')
        hashes[str(path.relative_to(root))] = file_sha256(path)
    return hashes


def solve(install, run_dir, netlist_name, dataset_name):
    run_dir = run_dir.resolve(strict=True)
    netlist = staged_path(run_dir, netlist_name)
    dataset = staged_path(run_dir, dataset_name)
    if not netlist.is_file() or not netlist.stat().st_size:
        raise ValueError('expected a nonempty staged ADS netlist')
    if dataset.suffix.lower() != '.ds' or not dataset.parent.is_dir():
        raise ValueError('expected a .ds path with an existing parent directory')
    if dataset.exists():
        raise ValueError('expected dataset already exists; use a new run directory')
    install = install.resolve(strict=True)
    environment = os.environ.copy()
    configured = environment.get('HPEESOF_DIR')
    if configured and Path(configured).resolve() != install:
        raise ValueError('load the selected ADS profile before solving')
    environment['HPEESOF_DIR'] = str(install)
    solver, reader = (install / 'bin' / name for name in ('hpeesofsimScript','dsdump'))
    for tool in (solver,reader):
        if not tool.is_file() or not os.access(str(tool),os.X_OK):
            raise ValueError('ADS executable unavailable: {}'.format(tool))
    # --dataset is not passed to ADS: the actual name is determined by the netlist.
    # Reject obvious external destinations; this is not a sandbox for arbitrary vendor code.
    with netlist.open('r', encoding='utf-8', errors='replace') as stream:
        for line in stream:
            if re.search(r'(?i)\b(?:TopDesignName|Dataset(?:Name)?|OutputFile)\s*=\s*["\x27]?(?:/|\.\./|[^\s"]*/\.\./)', line):
                raise ValueError('stage outputs locally; external output directive detected')
    initial = inputs(run_dir)
    evidence = run_dir / '.ads-run'
    evidence.mkdir(mode=0o700)
    name = str(netlist.relative_to(run_dir))
    report = dict(schema=1, run_id=uuid.uuid4().hex, ads_install=str(install), netlist=name,
                  inputs=initial, netlist_sha256=initial[name], dataset=str(dataset.relative_to(run_dir)),
                  started_utc=datetime.now(timezone.utc).isoformat(),status='running',converged=None)
    write_status(evidence,report)
    try:
        report['solver_exit'] = invoke([str(solver),str(run_dir),name],run_dir,
                                      evidence/'solver.stdout',evidence/'solver.stderr',environment)
        if report['solver_exit'] != 0:
            raise RuntimeError('ADS solver exited with {}'.format(report['solver_exit']))
        for log in ('solver.stdout','solver.stderr'):
            if (evidence/log).exists():
                with (evidence/log).open('r',errors='replace') as stream:
                    if any(re.search(r'(?i)^\s*(?:fatal\b|error detected by hpeesofsim)', line) for line in stream):
                        raise RuntimeError('fatal solver diagnostic in '+log)
        staged_path(run_dir,dataset_name)
        if not dataset.is_file() or not dataset.stat().st_size:
            raise RuntimeError('solver did not create the expected nonempty dataset')
        for item, expected in initial.items():
            if file_sha256(staged_path(run_dir,item)) != expected:
                raise RuntimeError('staged input changed: '+item)
        dump = evidence / 'dataset.txt'
        before = file_sha256(dataset)
        report['dsdump_exit'] = invoke([str(reader),str(dataset)],run_dir,dump,evidence/'dsdump.stderr',environment)
        if report['dsdump_exit'] != 0 or not dump.stat().st_size:
            raise RuntimeError('dsdump did not produce a usable export')
        if file_sha256(staged_path(run_dir,dataset_name)) != before:
            raise RuntimeError('dataset changed during export')
        if dump.is_symlink() or dataset.stat().st_nlink != 1 or dump.stat().st_nlink != 1:
            raise RuntimeError('unexpected shared dataset or dump')
        report.update(dataset_sha256=before, dataset_dump=str(dump.relative_to(run_dir)),
                      dataset_dump_sha256=file_sha256(dump), status='exported')
    except (Exception,KeyboardInterrupt) as exc:
        report.update(status='interrupted_unknown' if isinstance(exc,KeyboardInterrupt) else 'failed',error=str(exc))
        raise
    finally:
        report['ended_utc'] = datetime.now(timezone.utc).isoformat()
        report['actual_datasets'] = sorted(str(p.relative_to(run_dir)) for p in run_dir.rglob('*') if p.suffix.lower()=='.ds')
        write_status(evidence,report)
    return evidence / 'status.json'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',nargs='?',choices=['solve','status','collect','doctor'],default='solve')
    p.add_argument('--install',type=Path,default=os.environ.get('HPEESOF_DIR'))
    p.add_argument('--source',type=Path,help='create a new run and copy named inputs from this directory')
    p.add_argument('--input',action='append',default=[])
    p.add_argument('--run-dir',type=Path)
    p.add_argument('--netlist')
    p.add_argument('--expect-dataset','--dataset',dest='dataset')
    a=p.parse_args()
    if a.action in ('solve','doctor') and not a.install:
        p.error('select --install or HPEESOF_DIR')
    if a.action=='doctor':
        tools={name:os.access(str(a.install/'bin'/name),os.X_OK) for name in ('hpeesofsimScript','dsdump')}
        print(json.dumps(dict(evidence='detected',install=str(a.install.resolve()),tools=tools,
                              sdk_python=os.environ.get('ADS_PYTHON'),python=sys.executable)))
        return 0 if all(tools.values()) else 1
    if not a.run_dir:
        p.error('provide --run-dir')
    if a.action!='solve':
        info=json.loads((a.run_dir/'.ads-run'/'status.json').read_text(encoding='utf-8'))
        if a.action=='collect' and (info['status']!='exported' or file_sha256(staged_path(a.run_dir,info['dataset']))!=info['dataset_sha256']):
            raise ValueError('no unchanged exported dataset')
        if a.action == 'collect' and 'dataset_dump_sha256' in info:
            dump = a.run_dir / '.ads-run' / 'dataset.txt'
            if dump.is_symlink() or file_sha256(dump) != info['dataset_dump_sha256']:
                raise ValueError('dataset dump changed since export')
        print(json.dumps(info))
        return 0
    if not a.netlist or not a.dataset or (a.input and not a.source):
        p.error('provide --netlist and --expect-dataset; --input requires --source')
    if a.source:
        stage(a.source,a.run_dir,[a.netlist]+a.input)
    print(solve(a.install,a.run_dir,a.netlist,a.dataset))
    return 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,RuntimeError,ValueError,KeyError) as error:
        sys.exit('ADS: {}'.format(error))
