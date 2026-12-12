"""Conservative observations for legacy GUI simulations. Prefer a native solver child."""
from collections import namedtuple
import math
import os
from pathlib import Path
import subprocess
import time
from .session import sha256_file, _start_ticks, _status_uid, SessionError

DEFAULT_DSDUMP = '/opt/ADS2020/bin/dsdump'


class SimulationError(RuntimeError):
    pass


class SimulationTimeout(SimulationError):
    pass


class SimulatorIdentity(namedtuple('Simulator','pid start_ticks cwd cmdline')):
    __slots__=()

    @property
    def token(self):
        return '{}:{}'.format(self.pid,self.start_ticks)

    def key(self):
        return self.pid,self.start_ticks


class ProcfsSimulatorLocator:
    def __init__(self, ads_user=None, uid=None, proc_root='/proc'):
        if uid is None:
            import pwd
            uid = pwd.getpwnam(ads_user).pw_uid if ads_user is not None else os.getuid()
        self.uid=uid
        self.proc_root=Path(proc_root).absolute()

    def _read_identity(self,pid):
        p=self.proc_root/str(pid)
        if (p/'comm').read_text().strip()!='hpeesofsim' or _status_uid((p/'status').read_text())!=self.uid:
            return None
        ticks=_start_ticks((p/'stat').read_text())
        link=p/'cwd'
        cwd=os.readlink(str(link)) if link.is_symlink() or self.proc_root==Path('/proc') else link.read_text().strip()
        args=tuple(v.decode('utf-8','replace') for v in (p/'cmdline').read_bytes().split(b'\0') if v)
        return SimulatorIdentity(pid,ticks,os.path.realpath(cwd),args)

    def _observed(self,pid):
        try:
            return self._read_identity(pid)
        except (FileNotFoundError,ProcessLookupError):
            try:
                (self.proc_root/str(pid)).stat()
            except (FileNotFoundError,ProcessLookupError):
                return None
            raise SimulationError('incomplete process identity; exit unknown')
        except (OSError,ValueError,SessionError) as error:
            raise SimulationError('cannot confirm process identity; exit unknown') from error

    def snapshot(self):
        found={}
        for p in self.proc_root.iterdir():
            if p.name.isdigit():
                item=self._observed(int(p.name))
                if item is not None:
                    found[item.pid]=item
        return found

    def exact_alive(self,identity):
        item=self._observed(identity.pid)
        return item is not None and item.key()==identity.key()


def parse_identity_token(token):
    try:
        a,b=map(int,token.split(':'))
        if a<=0 or b<=0:
            raise ValueError()
        return a,b
    except (ValueError,AttributeError):
        raise SimulationError('expected positive PID:START_TICKS')


def baseline_keys(tokens):
    return frozenset(parse_identity_token(t) for t in tokens)


def log_cursor(path):
    try:
        s=os.stat(path)
    except FileNotFoundError:
        return 'absent'
    return '{}:{}:{}'.format(s.st_dev,s.st_ino,s.st_size)


def _markers(path,markers,since,cursor):
    if not markers:
        return False
    try:
        with open(path,'rb') as handle:
            st=os.fstat(handle.fileno())
            if st.st_mtime<since:
                return False
            if cursor and cursor!='absent':
                dev,inode,offset=map(int,cursor.split(':'))
                if (dev,inode)!=(st.st_dev,st.st_ino) or st.st_size<offset or offset<0:
                    raise SimulationError('log rotated or truncated')
                handle.seek(offset)
            text=handle.read().decode('utf-8','replace')
            return all(m and m in text for m in markers)
    except FileNotFoundError:
        return False


SimulationEvidence=namedtuple('SimulationEvidence','simulator dataset dataset_sha256 dataset_size log_path required_log_markers')
DatasetDump=namedtuple('DatasetDump','command stdout stderr returncode')


def _signature(path,since):
    try:
        stat=path.stat()
    except FileNotFoundError:
        return None
    if path.is_symlink() or not path.is_file() or stat.st_size<=0 or stat.st_mtime<since:
        return None
    return stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns


def wait_for_simulation(locator,baseline,dataset,started_after,timeout_seconds,log_path=None,
                        required_log_markers=(),poll_interval=0.1,settle_seconds=0.5,
                        expected_cwd=None,cursor=None):
    if not os.path.isabs(dataset) or (log_path and not os.path.isabs(log_path)):
        raise SimulationError('expected absolute paths')
    if not all(math.isfinite(v) for v in (started_after,timeout_seconds,poll_interval,settle_seconds)) or min(started_after,timeout_seconds,poll_interval)<=0 or settle_seconds<0:
        raise SimulationError('invalid time bounds')
    path=Path(dataset)
    deadline=time.monotonic()+timeout_seconds
    selected=stable=None
    while time.monotonic()<deadline:
        candidates=[item for item in locator.snapshot().values() if item.key() not in baseline]
        if len(candidates)>1:
            raise SimulationError('multiple new hpeesofsim processes')
        if not log_path or not required_log_markers:
            raise SimulationError('need a run-specific log and completion marker')
        if selected and (not candidates or candidates[0].key()!=selected.key()):
            raise SimulationError('simulator identity changed or exited')
        if candidates:
            selected=candidates[0]
            if expected_cwd and selected.cwd!=os.path.realpath(expected_cwd):
                raise SimulationError('new simulator is not in the expected working directory')
        sig=_signature(path,started_after)
        if sig!=stable:
            stable=sig
            changed=time.monotonic()
        if selected and sig and time.monotonic()-changed>=settle_seconds and _markers(log_path,required_log_markers,started_after,cursor):
            digest=sha256_file(path)
            if _signature(path,started_after)==sig and locator.exact_alive(selected):
                return SimulationEvidence(selected,str(path.resolve()),digest,sig[2],log_path,tuple(required_log_markers))
        time.sleep(poll_interval)
    raise SimulationTimeout('no unambiguous current simulation evidence')


def dump_dataset(dataset,executable=DEFAULT_DSDUMP,timeout_seconds=30.0):
    for path in (dataset,executable):
        if not os.path.isabs(path) or not os.path.isfile(path):
            raise SimulationError('expected an absolute file path')
    if not os.access(executable,os.X_OK):
        raise SimulationError('dsdump is not executable')
    command=(os.path.realpath(executable),os.path.realpath(dataset))
    try:
        result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout_seconds)
    except subprocess.TimeoutExpired as exc:
        raise SimulationTimeout('dsdump timed out') from exc
    out,err=(b.decode('utf-8','replace') for b in (result.stdout,result.stderr))
    if result.returncode or not out.strip():
        raise SimulationError('dsdump failed ({}): {}'.format(result.returncode,err[:500]))
    return DatasetDump(command,out,err,result.returncode)


def wait_for_simulator_exit(locator,identity,timeout_seconds,poll_interval=0.1):
    deadline=time.monotonic()+timeout_seconds
    while time.monotonic()<deadline:
        if not locator.exact_alive(identity):
            return True
        time.sleep(poll_interval)
    raise SimulationTimeout('exact simulator did not exit: '+identity.token)
