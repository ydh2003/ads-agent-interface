"""Prepare and execute one complete AEL job in a short-lived process."""

from __future__ import print_function

import os

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows-only local test fallback
    fcntl = None
    import msvcrt

from .backends.gemx_ads2020 import Ads2020GemxTransport, build_load_command
from .result import validate_nonce, wait_for_result
from .session import sha256_file


ENABLE_ENV = "ADS_BRIDGE_LITE_ENABLE"


class JobError(RuntimeError):
    pass


def require_enabled():
    if os.environ.get(ENABLE_ENV) != "1":
        raise JobError(
            "set {0}=1 to enable ADS command sending".format(ENABLE_ENV)
        )


def _inside(path, directory):
    path = os.path.realpath(path)
    directory = os.path.realpath(directory)
    try:
        return os.path.commonpath((path, directory)) == directory
    except AttributeError:
        prefix = directory.rstrip(os.sep) + os.sep
        return path == directory or path.startswith(prefix)


def validate_job_file(job_path, runtime_dir, expected_sha256):
    job_path = os.path.realpath(job_path)
    runtime_dir = os.path.realpath(runtime_dir)
    if not os.path.isdir(runtime_dir):
        raise JobError("runtime directory does not exist")
    if not _inside(job_path, runtime_dir) or job_path == runtime_dir:
        raise JobError("job file must stay inside the fixed runtime directory")
    if not os.path.isfile(job_path):
        raise JobError("job file does not exist")
    actual = sha256_file(job_path)
    if actual != expected_sha256.lower():
        raise JobError(
            "job SHA-256 mismatch: expected={0}, actual={1}".format(
                expected_sha256.lower(), actual
            )
        )
    return job_path, actual


class SerialJobLock(object):
    def __init__(self, runtime_dir):
        self.path = os.path.join(os.path.realpath(runtime_dir), ".job.lock")
        self.handle = None

    def __enter__(self):
        self.handle = open(self.path, "a+b")
        try:
            if fcntl is not None:
                fcntl.flock(
                    self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB
                )
            else:
                self.handle.seek(0)
                if not self.handle.read(1):
                    self.handle.write(b"0")
                    self.handle.flush()
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
        except (IOError, OSError):
            self.handle.close()
            self.handle = None
            raise JobError("another ADS Bridge Lite job is already running")
        return self

    def __exit__(self, exc_type, exc, traceback):
        if self.handle is not None:
            if fcntl is not None:
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            else:
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            self.handle.close()
            self.handle = None


def execute_job(
    identity,
    locator,
    job_path,
    job_sha256,
    runtime_dir,
    result_file,
    nonce,
    result_timeout=5.0,
    expected_marker=None,
    transport_factory=Ads2020GemxTransport,
):
    require_enabled()
    validate_nonce(nonce)
    job_path, actual_sha256 = validate_job_file(
        job_path, runtime_dir, job_sha256
    )
    result_file = os.path.realpath(result_file)
    expected_result = os.path.join(os.path.realpath(runtime_dir), "result.txt")
    if result_file != expected_result:
        raise JobError("result file must be <runtime-dir>/result.txt")

    with SerialJobLock(runtime_dir):
        locator.validate(identity)
        with open(result_file, "w"):
            pass
        command = build_load_command(job_path)
        transport = transport_factory(identity).send(command)
        result = wait_for_result(
            result_file,
            nonce,
            result_timeout,
            expected_marker=expected_marker,
        )
        locator.validate(identity)
        return actual_sha256, command, transport, result
