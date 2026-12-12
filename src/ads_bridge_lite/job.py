"""Serialize a complete AEL request; preserve a nonce-bound receipt even on failure."""
from contextlib import contextmanager, ExitStack
import json
import math
import os
from pathlib import Path
import socket
import time

from .backends.gemx_ads2020 import Ads2020GemxTransport, build_load_command
from .result import validate_nonce, wait_for_result
from .session import sha256_file

ENABLE_ENV = 'ADS_BRIDGE_LITE_ENABLE'


class JobError(RuntimeError):
    pass


def validate_job_file(job_path,runtime_dir,expected_sha256):
    root=Path(runtime_dir).resolve(strict=True)
    job=Path(job_path).resolve(strict=True)
    if root not in job.parents or not job.is_file() or job.name in ('result.txt','.job.lock'):
        raise JobError('expected a regular job inside the runtime directory')
    actual=sha256_file(job)
    if actual!=expected_sha256.lower():
        raise JobError('job SHA-256 mismatch')
    return str(job),actual


@contextmanager
def lock(path):
    with path.open('a+b') as handle:
        try:
            if os.name=='posix':
                import fcntl
                fcntl.flock(handle,fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            raise JobError('another bridge job is running') from exc
        yield  # Closing this descriptor releases the lock.


def save(path,record):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    temp.replace(path)


def execute_job(identity,locator,job_path,job_sha256,runtime_dir,result_file,nonce,
                result_timeout=5.0,expected_marker=None,transport_factory=Ads2020GemxTransport):
    if os.environ.get(ENABLE_ENV)!='1':
        raise JobError('set ADS_BRIDGE_LITE_ENABLE=1 to send a job')
    validate_nonce(nonce)
    if not math.isfinite(result_timeout) or result_timeout <= 0:
        raise JobError('expected a finite positive result timeout')
    root=Path(runtime_dir).resolve(strict=True)
    result_path=root/'result.txt'
    if Path(result_file).resolve()!=result_path or result_path.is_symlink():
        raise JobError('expected result.txt inside runtime directory')
    if result_path.exists() and (not result_path.is_file() or result_path.stat().st_nlink!=1):
        raise JobError('unsafe result path')
    with ExitStack() as stack:
        stack.enter_context(lock(root/'.job.lock'))
        if hasattr(identity,'start_ticks'):
            locks=Path.home()/'.ads-agent-locks'
            locks.mkdir(mode=0o700,exist_ok=True)
            if locks.is_symlink() or (os.name=='posix' and (locks.stat().st_uid!=os.getuid() or locks.stat().st_mode & 0o077)):
                raise JobError('expected a private session lock directory')
            stack.enter_context(lock(locks/'{}-{}-{}'.format(socket.gethostname(),identity.pid,identity.start_ticks)))
        job_path,actual=validate_job_file(job_path,root,job_sha256)
        locator.validate(identity)
        receipts=root/'receipts'
        receipts.mkdir(mode=0o700,exist_ok=True)
        if receipts.is_symlink():
            raise JobError('unexpected receipts link')
        path=receipts/(nonce+'.json')
        record=dict(nonce=nonce,job_sha256=actual,started=time.time(),state='not_sent',
                    pid=getattr(identity,'pid',None),start_ticks=getattr(identity,'start_ticks',None))
        with path.open('x') as stream:
            json.dump(record,stream)
        try:
            sender=transport_factory(identity)
            command=build_load_command(job_path)
            result_path.write_bytes(b'')
            record['state']='dispatched_unknown'
            save(path,record)
            transport=sender.send(command)
            result=wait_for_result(str(result_path),nonce,result_timeout,expected_marker=expected_marker)
            record.update(raw=result.raw,job_status=result.status)
        finally:
            try:
                locator.validate(identity)
                record['identity_unchanged']=True
            except Exception:
                record['identity_unchanged']=False
                raise
            finally:
                record['checked']=time.time()
                save(path,record)
        record['state']='completed'
        save(path,record)
        return actual,command,transport,result
