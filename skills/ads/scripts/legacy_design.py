"""Submit a guarded schematic job to an existing Linux ADS Relay."""
import argparse
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import uuid
from solve_netlist import file_sha256, inputs, solve, staged_path

TEMPLATE = Path(__file__).resolve().parents[1] / 'assets' / 'legacy-design.ael.in'


def ael_string(value):
    text = str(value)
    if any(ord(c)<32 or ord(c)>126 for c in text):
        raise ValueError('legacy inputs require printable ASCII')
    return '"'+text.replace('\\','\\\\').replace('"','\\"')+'"'


def render_job(nonce,result,workspace,cellview,action,netlist=None,instance='',parameter='',expect='',value=''):
    fields=dict(NONCE=nonce,RESULT=result,WORKSPACE=workspace,CELLVIEW=cellview,ACTION=action,
                INSTANCE=instance,PARAMETER=parameter,EXPECT=expect,VALUE=value,NETLIST=netlist or '')
    fields={k:ael_string(v) for k,v in fields.items()}
    fields['PREFIX']='ads_workflow_'+nonce
    return re.sub(r'__([A-Z]+)__',lambda m:fields[m.group(1)],TEMPLATE.read_text(encoding='ascii'))


def confirm_local_library(root,name,confirmed):
    # This is deliberately not a general OA definitions parser. Require an explicit
    # operator check of the live mapping, plus a unique simple local DEFINE.
    if not confirmed:
        raise ValueError('set requires --verified-library after confirming the live ADS mapping')
    if (root / 'lib.defs').is_symlink():
        raise ValueError('linked lib.defs is unsupported for edits')
    paths=[]
    write_paths=[]
    for line in (root/'lib.defs').read_text(encoding='utf-8').splitlines():
        if re.match(r'^\s*ASSIGN\s+',line,re.I):
            words=shlex.split(line, comments=True)
            if len(words)>=3 and words[1]==name and words[2].lower()=='writepath':
                if len(words)!=4 or any(c in words[3] for c in '$%~'):
                    raise ValueError('unsupported library writePath')
                write_paths.append((root/words[3]).resolve(strict=True))
        if not re.match(r'^\s*DEFINE\s+',line,re.I):
            continue
        words=shlex.split(line, comments=True)
        if len(words)>=2 and words[1]==name:
            if len(words)!=3 or any(c in words[2] for c in '$%~'):
                raise ValueError('unsupported library definition')
            paths.append((root/words[2]).resolve(strict=True))
    if len(paths)!=1 or paths[0]!=confirmed.resolve(strict=True) or root not in paths[0].parents or not paths[0].is_dir():
        raise ValueError('unconfirmed, ambiguous or external library; use read-only mode')
    if write_paths and write_paths != paths:
        raise ValueError('ambiguous or different library writePath')
    return paths[0]


def execute(args):
    if not math.isfinite(args.result_timeout) or args.result_timeout<=0:
        raise ValueError('expected positive finite timeout')
    workspace=args.workspace.resolve(strict=True)
    if not (workspace/'lib.defs').is_file() or not re.fullmatch(r'[^:\s]+:[^:\s]+:schematic',args.cellview):
        raise ValueError('expected existing workspace and library:cell:schematic')
    if args.action=='set':
        name, cell, view = args.cellview.split(':')
        library = confirm_local_library(workspace, name, args.verified_library)
        if cell in ('.','..') or '/' in cell or '\\' in cell:
            raise ValueError('expected a single local cell')
        source = library / cell / view / 'sch.oa'
        if (source.resolve(strict=True) != source or not source.is_file()
                or source.stat().st_nlink != 1):
            raise ValueError('expected an unlinked local schematic copy')
    runtime=args.runtime_dir.resolve(strict=True)
    if not runtime.is_dir() or runtime.stat().st_uid!=os.getuid() or runtime.stat().st_mode & 0o077:
        raise ValueError('use a private runtime directory')
    install=args.install.resolve(strict=True)
    run=args.run_dir.resolve()
    run.mkdir(mode=0o700,parents=True,exist_ok=True)
    evidence=run/'.ads-design'
    netlist=None
    if args.action!='read':
        netlist=staged_path(run,args.netlist)
        if evidence in netlist.parents or netlist.exists() or not netlist.parent.is_dir():
            raise ValueError('expected unused netlist output')
    if args.dataset:
        if not netlist:
            raise ValueError('solve requires netlist or set')
        dataset=staged_path(run,args.dataset)
        if dataset==netlist or evidence in dataset.parents or dataset.suffix.lower()!='.ds' or not dataset.parent.is_dir() or (run/'.ads-run').exists():
            raise ValueError('expected fresh batch run and unused .ds path')
        inputs(run)
        if os.environ.get('HPEESOF_DIR') and Path(os.environ['HPEESOF_DIR']).resolve()!=install:
            raise ValueError('installation mismatch')
        for name in ('hpeesofsimScript','dsdump'):
            tool=install/'bin'/name
            if not tool.is_file() or not os.access(str(tool),os.X_OK):
                raise ValueError('missing ADS executable: '+name)
    nonce=uuid.uuid4().hex
    job=runtime/('schematic-'+nonce+'.ael')
    text=render_job(nonce,runtime/'result.txt',workspace,args.cellview,args.action,netlist,
                    args.instance,args.parameter,args.expect,args.value)
    evidence.mkdir(mode=0o700)
    with job.open('x',encoding='ascii',newline='\n') as stream:
        stream.write(text)
    command=[sys.executable,'-m','ads_bridge_lite','--ads-pid',str(args.ads_pid),'run-job',
             '--transport','relay','--runtime-dir',str(runtime),'--relay-trigger',args.relay_trigger,
             '--workspace',str(workspace),'--require-install',str(install),'--job',str(job),
             '--job-sha256',file_sha256(job),'--nonce',nonce,'--result-timeout',str(args.result_timeout)]
    (evidence/'nonce').write_text(nonce+'\n')
    with (evidence/'bridge.stdout').open('xb') as out,(evidence/'bridge.stderr').open('xb') as err:
        completed=subprocess.run(command,stdout=out,stderr=err)
    if completed.returncode:
        raise RuntimeError('job failed or uncertain; inspect {} before retry'.format(evidence))
    if netlist and (netlist.is_symlink() or not netlist.is_file() or not netlist.stat().st_size):
        raise RuntimeError('expected fresh netlist')
    print(evidence/'bridge.stdout',flush=True)
    if args.dataset:
        print(solve(install,run,args.netlist,args.dataset))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ads-pid',type=int,required=True)
    for name in ('runtime-dir','workspace','run-dir'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--cellview',required=True)
    p.add_argument('--verified-library',type=Path)
    install=os.environ.get('HPEESOF_DIR')
    p.add_argument('--install',type=Path,required=not install,default=install)
    p.add_argument('--result-timeout',type=float,default=60)
    p.add_argument('--relay-trigger',choices=['auto','atspi','x11'],default='auto')
    p.add_argument('--netlist',default='circuit.net')
    p.add_argument('--dataset','--expect-dataset')
    sub=p.add_subparsers(dest='action')
    sub.add_parser('netlist')
    for name in ('read','set'):
        cmd=sub.add_parser(name)
        for k in ('instance','parameter'):
            cmd.add_argument('--'+k,required=True)
        if name=='set':
            cmd.add_argument('--value',required=True)
            cmd.add_argument('--expect',required=True)
    p.set_defaults(instance='',parameter='',expect='',value='')
    args=p.parse_args()
    if not args.action or os.name!='posix' or not os.path.isdir('/proc'):
        p.error('choose read, set or netlist on the Linux ADS host')
    if os.environ.get('ADS_BRIDGE_LITE_ENABLE')!='1':
        p.error('set ADS_BRIDGE_LITE_ENABLE=1 to send the ADS job')
    execute(args)


if __name__=='__main__':
    try:
        main()
    except (OSError,RuntimeError,ValueError) as exc:
        sys.exit('ADS design: '+str(exc))
