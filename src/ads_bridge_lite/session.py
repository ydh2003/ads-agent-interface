"""Discover and freeze one already-running ADS process through procfs."""

from __future__ import print_function

import hashlib
import os

try:
    import pwd
except ImportError:  # pragma: no cover - local Windows test environment
    pwd = None


class SessionError(RuntimeError):
    pass


class SessionNotFound(SessionError):
    pass


class MultipleSessions(SessionError):
    pass


class SessionChanged(SessionError):
    pass


def _read_bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


def _read_text(path):
    return _read_bytes(path).decode("utf-8", "replace")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _status_uid(text):
    for line in text.splitlines():
        if line.startswith("Uid:"):
            fields = line.split()
            if len(fields) >= 2:
                return int(fields[1])
    raise SessionError("process status has no Uid field")


def _start_ticks(text):
    try:
        return int(text.rsplit(")", 1)[1].strip().split()[19])
    except (IndexError, ValueError):
        raise SessionError("unable to parse process start ticks")


def _cmdline(path):
    return tuple(
        item.decode("utf-8", "replace")
        for item in _read_bytes(path).split(b"\0")
        if item
    )


def _portmapper(tokens, required=True):
    for index, token in enumerate(tokens):
        if token == "-portmapper" and index + 1 < len(tokens):
            try:
                return int(tokens[index + 1])
            except ValueError:
                raise SessionError("invalid ADS portmapper value")
    if required:
        raise SessionError("target ADS has no -portmapper argument")
    return None


def _proc_link(path, synthetic=False):
    try:
        return os.path.realpath(os.readlink(path))
    except OSError:
        if synthetic and os.path.isfile(path):
            return os.path.realpath(_read_text(path).strip())
        raise


def _mapped_library(maps_path, library_name="libgemx_nvt.so"):
    with open(maps_path, "r") as stream:
        for line in stream:
            fields = line.rstrip("\n").split(None, 5)
            if len(fields) == 6 and library_name in fields[5]:
                return os.path.realpath(fields[5])
    raise SessionError("target ADS has no mapped {0}".format(library_name))


def _environment(path):
    values = {}
    for item in _read_bytes(path).split(b"\0"):
        if not item or b"=" not in item:
            continue
        key, value = item.split(b"=", 1)
        values[key.decode("utf-8", "replace")] = value.decode(
            "utf-8", "replace"
        )
    return values


def read_process_environment(proc_root, pid):
    return _environment(os.path.join(proc_root, str(pid), "environ"))


def sanitize_loader_path(value, require_existing=True):
    components = []
    seen = set()
    for raw in value.split(os.pathsep):
        if not raw:
            continue
        path = os.path.realpath(raw)
        if not os.path.isabs(path):
            continue
        if require_existing and not os.path.isdir(path):
            continue
        if path in seen:
            continue
        seen.add(path)
        components.append(path)
    if not components:
        raise SessionError("ADS loader path has no usable absolute directories")
    return tuple(components)


def loader_path_sha256(components):
    text = os.pathsep.join(components).encode("utf-8")
    return hashlib.sha256(text).hexdigest()


class AdsIdentity(object):
    __slots__ = (
        "user",
        "uid",
        "pid",
        "start_ticks",
        "cwd",
        "portmapper",
        "library",
        "library_sha256",
        "loader_components",
        "loader_sha256",
    )

    def __init__(
        self,
        user,
        uid,
        pid,
        start_ticks,
        cwd,
        portmapper,
        library,
        library_sha256,
        loader_components,
    ):
        self.user = user
        self.uid = uid
        self.pid = pid
        self.start_ticks = start_ticks
        self.cwd = cwd
        self.portmapper = portmapper
        self.library = library
        self.library_sha256 = library_sha256
        self.loader_components = tuple(loader_components)
        self.loader_sha256 = loader_path_sha256(self.loader_components)

    def stable_tuple(self):
        return (
            self.user,
            self.uid,
            self.pid,
            self.start_ticks,
            self.cwd,
            self.portmapper,
            self.library,
            self.library_sha256,
            self.loader_components,
        )

    def summary_lines(self):
        return (
            "ADS_USER={0}".format(self.user),
            "ADS_PID={0}".format(self.pid),
            "ADS_START_TICKS={0}".format(self.start_ticks),
            "ADS_CWD={0}".format(self.cwd),
            "ADS_PORTMAPPER={0}".format(self.portmapper),
            "LIBGEMX_PATH={0}".format(self.library),
            "LIBGEMX_SHA256={0}".format(self.library_sha256),
            "ADS_LOADER_ENV_COMPONENT_COUNT={0}".format(
                len(self.loader_components)
            ),
            "ADS_LOADER_ENV_SHA256={0}".format(self.loader_sha256),
        )


class ProcfsAdsLocator(object):
    def __init__(
        self, ads_user=None, uid=None, proc_root="/proc", target_pid=None,
        require_portmapper=True,
    ):
        if ads_user is None:
            if uid is None:
                uid = os.getuid()
            if pwd is None:
                raise SessionError("ADS session discovery requires Linux pwd support")
            ads_user = pwd.getpwuid(uid).pw_name
        if uid is None:
            if pwd is None:
                raise SessionError("ADS session discovery requires Linux pwd support")
            uid = pwd.getpwnam(ads_user).pw_uid
        self.ads_user = ads_user
        self.uid = uid
        self.proc_root = os.path.abspath(proc_root)
        self.target_pid = target_pid
        self.require_portmapper = require_portmapper

    def _process_dir(self, pid):
        return os.path.join(self.proc_root, str(pid))

    def _matching_pids(self):
        matches = []
        names = os.listdir(self.proc_root) if self.target_pid is None else (str(self.target_pid),)
        for name in names:
            if not name.isdigit():
                continue
            process_dir = self._process_dir(int(name))
            try:
                if _read_text(os.path.join(process_dir, "comm")).strip() != "hpeesofde":
                    continue
                if _status_uid(_read_text(os.path.join(process_dir, "status"))) != self.uid:
                    continue
                matches.append(int(name))
            except (IOError, OSError, SessionError):
                continue
        return sorted(matches)

    def _read_identity(self, pid):
        process_dir = self._process_dir(pid)
        tokens = _cmdline(os.path.join(process_dir, "cmdline"))
        library = _mapped_library(os.path.join(process_dir, "maps"))
        if not os.path.isfile(library):
            raise SessionError("mapped GEMX library is not a readable file")
        environment = _environment(os.path.join(process_dir, "environ"))
        loader = sanitize_loader_path(environment.get("LD_LIBRARY_PATH", ""))
        return AdsIdentity(
            user=self.ads_user,
            uid=self.uid,
            pid=pid,
            start_ticks=_start_ticks(_read_text(os.path.join(process_dir, "stat"))),
            cwd=_proc_link(
                os.path.join(process_dir, "cwd"),
                synthetic=self.proc_root != os.path.abspath("/proc"),
            ),
            portmapper=_portmapper(tokens, required=self.require_portmapper),
            library=library,
            library_sha256=sha256_file(library),
            loader_components=loader,
        )

    def locate(self):
        matches = self._matching_pids()
        if not matches:
            if self.target_pid is not None:
                raise SessionNotFound(
                    "ADS PID {0} was not found for the selected user".format(self.target_pid)
                )
            raise SessionNotFound("no existing ADS hpeesofde process found")
        if len(matches) != 1:
            raise MultipleSessions(
                "expected one ADS hpeesofde process, found {0}".format(
                    len(matches)
                )
            )
        return self._read_identity(matches[0])

    def validate(self, expected):
        current = self.locate()
        if current.stable_tuple() != expected.stable_tuple():
            raise SessionChanged("ADS identity changed during the job")
        return current
