"""Minimal external lifecycle checks for ADS simulator processes and datasets."""

from __future__ import print_function

import os
import subprocess
import time

try:
    import pwd
except ImportError:  # pragma: no cover - local Windows test environment
    pwd = None

from .session import sha256_file


DEFAULT_DSDUMP = "/opt/ADS2020/bin/dsdump"


class SimulationError(RuntimeError):
    pass


class SimulationTimeout(SimulationError):
    pass


def _read_bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


def _read_text(path):
    return _read_bytes(path).decode("utf-8", "replace")


def _status_uid(text):
    for line in text.splitlines():
        if line.startswith("Uid:"):
            fields = line.split()
            if len(fields) >= 2:
                return int(fields[1])
    raise SimulationError("simulator status has no Uid field")


def _start_ticks(text):
    try:
        return int(text.rsplit(")", 1)[1].strip().split()[19])
    except (IndexError, ValueError):
        raise SimulationError("unable to parse simulator start ticks")


def _cmdline(path):
    return tuple(
        item.decode("utf-8", "replace")
        for item in _read_bytes(path).split(b"\0")
        if item
    )


def _proc_link(path, synthetic=False):
    try:
        return os.path.realpath(os.readlink(path))
    except OSError:
        if synthetic and os.path.isfile(path):
            return os.path.realpath(_read_text(path).strip())
        raise


class SimulatorIdentity(object):
    __slots__ = ("pid", "start_ticks", "cwd", "cmdline")

    def __init__(self, pid, start_ticks, cwd, cmdline):
        self.pid = pid
        self.start_ticks = start_ticks
        self.cwd = cwd
        self.cmdline = tuple(cmdline)

    @property
    def token(self):
        return "{0}:{1}".format(self.pid, self.start_ticks)

    def key(self):
        return self.pid, self.start_ticks


class ProcfsSimulatorLocator(object):
    def __init__(self, ads_user=None, uid=None, proc_root="/proc"):
        if ads_user is None:
            if uid is None:
                uid = os.getuid()
            if pwd is None:
                raise SimulationError("simulator discovery requires Linux pwd support")
            ads_user = pwd.getpwuid(uid).pw_name
        if uid is None:
            if pwd is None:
                raise SimulationError("simulator discovery requires Linux pwd support")
            uid = pwd.getpwnam(ads_user).pw_uid
        self.ads_user = ads_user
        self.uid = uid
        self.proc_root = os.path.abspath(proc_root)

    def _process_dir(self, pid):
        return os.path.join(self.proc_root, str(pid))

    def _read_identity(self, pid):
        process_dir = self._process_dir(pid)
        if _read_text(os.path.join(process_dir, "comm")).strip() != "hpeesofsim":
            return None
        if _status_uid(_read_text(os.path.join(process_dir, "status"))) != self.uid:
            return None
        return SimulatorIdentity(
            pid=pid,
            start_ticks=_start_ticks(_read_text(os.path.join(process_dir, "stat"))),
            cwd=_proc_link(
                os.path.join(process_dir, "cwd"),
                synthetic=self.proc_root != os.path.abspath("/proc"),
            ),
            cmdline=_cmdline(os.path.join(process_dir, "cmdline")),
        )

    def snapshot(self):
        identities = {}
        for name in os.listdir(self.proc_root):
            if not name.isdigit():
                continue
            try:
                identity = self._read_identity(int(name))
            except (IOError, OSError, SimulationError):
                continue
            if identity is not None:
                identities[identity.pid] = identity
        return identities

    def exact_alive(self, identity):
        try:
            current = self._read_identity(identity.pid)
        except (IOError, OSError, SimulationError):
            return False
        return current is not None and current.start_ticks == identity.start_ticks


def parse_identity_token(token):
    try:
        pid_text, ticks_text = token.split(":", 1)
        pid = int(pid_text)
        ticks = int(ticks_text)
    except (AttributeError, TypeError, ValueError):
        raise SimulationError(
            "simulator identity must use PID:START_TICKS"
        )
    if pid <= 0 or ticks <= 0:
        raise SimulationError("simulator identity values must be positive")
    return pid, ticks


def baseline_keys(tokens):
    return frozenset(parse_identity_token(token) for token in tokens)


def _fresh_dataset_signature(path, started_after):
    try:
        stat_result = os.stat(path)
    except OSError:
        return None
    if not os.path.isfile(path) or stat_result.st_size <= 0:
        return None
    if stat_result.st_mtime + 0.001 < started_after:
        return None
    return stat_result.st_size, stat_result.st_mtime


def _log_has_markers(path, markers):
    if not markers:
        return True
    try:
        text = _read_text(path)
    except (IOError, OSError):
        return False
    return all(marker in text for marker in markers)


class SimulationEvidence(object):
    __slots__ = (
        "simulator",
        "dataset",
        "dataset_sha256",
        "dataset_size",
        "log_path",
        "required_log_markers",
    )

    def __init__(
        self,
        simulator,
        dataset,
        dataset_sha256,
        dataset_size,
        log_path,
        required_log_markers,
    ):
        self.simulator = simulator
        self.dataset = dataset
        self.dataset_sha256 = dataset_sha256
        self.dataset_size = dataset_size
        self.log_path = log_path
        self.required_log_markers = tuple(required_log_markers)


def wait_for_simulation(
    locator,
    baseline,
    dataset,
    started_after,
    timeout_seconds,
    log_path=None,
    required_log_markers=(),
    poll_interval=0.1,
    settle_seconds=0.5,
):
    if not os.path.isabs(dataset):
        raise SimulationError("dataset path must be absolute")
    dataset = os.path.realpath(dataset)
    if log_path is not None:
        if not os.path.isabs(log_path):
            raise SimulationError("simulation log path must be absolute")
        log_path = os.path.realpath(log_path)

    deadline = time.time() + timeout_seconds
    simulator = None
    stable_signature = None
    stable_since = None
    last_state = "no new simulator and no current dataset"

    while time.time() < deadline:
        current = locator.snapshot()
        new_identities = [
            identity
            for identity in current.values()
            if identity.key() not in baseline
        ]

        if simulator is None:
            if len(new_identities) > 1:
                raise SimulationError(
                    "multiple new hpeesofsim processes appeared: {0}".format(
                        ",".join(item.token for item in new_identities)
                    )
                )
            if len(new_identities) == 1:
                simulator = new_identities[0]
        elif not locator.exact_alive(simulator):
            raise SimulationError(
                "exact simulator exited before completion evidence: {0}".format(
                    simulator.token
                )
            )

        signature = _fresh_dataset_signature(dataset, started_after)
        if signature is None:
            stable_signature = None
            stable_since = None
        elif signature != stable_signature:
            stable_signature = signature
            stable_since = time.time()

        dataset_stable = (
            signature is not None
            and stable_since is not None
            and time.time() - stable_since >= settle_seconds
        )
        log_ready = _log_has_markers(log_path, required_log_markers)

        last_state = (
            "simulator={0}, dataset_signature={1}, dataset_stable={2}, "
            "log_ready={3}"
        ).format(
            "" if simulator is None else simulator.token,
            signature,
            dataset_stable,
            log_ready,
        )
        if simulator is not None and dataset_stable and log_ready:
            return SimulationEvidence(
                simulator=simulator,
                dataset=dataset,
                dataset_sha256=sha256_file(dataset),
                dataset_size=signature[0],
                log_path=log_path,
                required_log_markers=required_log_markers,
            )
        time.sleep(poll_interval)

    raise SimulationTimeout(
        "simulation completion evidence timed out: {0}".format(last_state)
    )


class DatasetDump(object):
    __slots__ = ("command", "stdout", "stderr", "returncode")

    def __init__(self, command, stdout, stderr, returncode):
        self.command = tuple(command)
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def dump_dataset(dataset, executable=DEFAULT_DSDUMP, timeout_seconds=30.0):
    if not os.path.isabs(dataset):
        raise SimulationError("dataset path must be absolute")
    if not os.path.isabs(executable):
        raise SimulationError("dsdump executable path must be absolute")
    dataset = os.path.realpath(dataset)
    executable = os.path.realpath(executable)
    if not os.path.isfile(dataset):
        raise SimulationError("dataset is not a readable file")
    if not os.path.isfile(executable) or not os.access(executable, os.X_OK):
        raise SimulationError("dsdump executable is not available")

    command = [executable, dataset]
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate()
        raise SimulationTimeout(
            "dsdump timed out; exact child PID {0} was terminated".format(
                process.pid
            )
        )

    stdout_text = stdout.decode("utf-8", "replace")
    stderr_text = stderr.decode("utf-8", "replace")
    result = DatasetDump(command, stdout_text, stderr_text, process.returncode)
    if process.returncode != 0:
        raise SimulationError(
            "dsdump failed with exit {0}: {1}".format(
                process.returncode, stderr_text[:500]
            )
        )
    return result


def wait_for_simulator_exit(
    locator, identity, timeout_seconds, poll_interval=0.1
):
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if not locator.exact_alive(identity):
            return True
        time.sleep(poll_interval)
    raise SimulationTimeout(
        "exact simulator did not exit: {0}".format(identity.token)
    )
