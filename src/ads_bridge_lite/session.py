"""Bind a Linux process identity. Only direct transport requires the qualified GEMX ABI."""
import hashlib
import os
from pathlib import Path
try:
    import pwd
except ImportError:
    pwd = None


class SessionError(RuntimeError):
    pass


class SessionNotFound(SessionError):
    pass


class MultipleSessions(SessionError):
    pass


class SessionChanged(SessionError):
    pass


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            digest.update(block)
    return digest.hexdigest()


def _status_uid(text):
    for line in text.splitlines():
        if line.startswith('Uid:'):
            return int(line.split()[1])
    raise SessionError('no process UID')


def _start_ticks(text):
    try:
        return int(text.rsplit(')', 1)[1].split()[19])
    except (IndexError,ValueError):
        raise SessionError('unable to parse process start ticks')


def _portmapper(tokens):
    if '-portmapper' not in tokens:
        raise SessionError('target ADS has no -portmapper argument')
    try:
        return int(tokens[tokens.index('-portmapper')+1])
    except (ValueError,IndexError):
        raise SessionError('invalid ADS portmapper value')


def _mapped_library(path):
    with path.open() as stream:
        for line in stream:
            fields = line.rstrip('\n').split(None, 5)
            if len(fields)==6 and os.path.basename(fields[5])=='libgemx_nvt.so':
                return os.path.realpath(fields[5])
    raise SessionError('target ADS has no mapped libgemx_nvt.so')


def read_process_environment(proc_root, pid):
    entries=(Path(proc_root)/str(pid)/'environ').read_bytes().split(b'\0')
    return dict(item.decode('utf-8','replace').split('=',1) for item in entries if b'=' in item)


def sanitize_loader_path(value, require_existing=True):
    paths=[]
    for raw in value.split(os.pathsep):
        if not os.path.isabs(raw):
            continue
        path=os.path.realpath(raw)
        if path not in paths and (not require_existing or os.path.isdir(path)):
            paths.append(path)
    if not paths:
        raise SessionError('ADS loader path has no usable absolute directories')
    return tuple(paths)


def loader_path_sha256(components):
    return hashlib.sha256(os.pathsep.join(components).encode('utf-8')).hexdigest()


class AdsIdentity:
    def __init__(self, user, uid, pid, start_ticks, cwd, portmapper=None, library=None,
                 library_sha256=None, loader_components=(), executable=None):
        self.user, self.uid, self.pid = user, uid, pid
        self.start_ticks, self.cwd, self.executable = start_ticks, cwd, executable
        self.portmapper, self.library = portmapper, library
        self.library_sha256 = library_sha256
        self.loader_components = tuple(loader_components)
        self.loader_sha256 = loader_path_sha256(self.loader_components)

    def stable_tuple(self):
        return (self.user,self.uid,self.pid,self.start_ticks,self.cwd,self.executable,
                self.portmapper,self.library,self.library_sha256,self.loader_components)

    def summary_lines(self):
        return ('ADS_USER={}'.format(self.user), 'ADS_PID={}'.format(self.pid),
                'ADS_START_TICKS={}'.format(self.start_ticks), 'ADS_CWD={}'.format(self.cwd),
                'ADS_EXE={}'.format(self.executable), 'ADS_PORTMAPPER={}'.format(self.portmapper),
                'LIBGEMX_PATH={}'.format(self.library), 'LIBGEMX_SHA256={}'.format(self.library_sha256),
                'ADS_LOADER_ENV_COMPONENT_COUNT={}'.format(len(self.loader_components)),
                'ADS_LOADER_ENV_SHA256={}'.format(self.loader_sha256))


class ProcfsAdsLocator:
    def __init__(self, ads_user=None, uid=None, proc_root='/proc', target_pid=None, require_portmapper=True):
        if ads_user is None or uid is None:
            if pwd is None:
                raise SessionError('ADS discovery requires Linux')
            if ads_user is None:
                ads_user = pwd.getpwuid(os.getuid() if uid is None else uid).pw_name
            if uid is None:
                uid = pwd.getpwnam(ads_user).pw_uid
        self.ads_user, self.uid = ads_user, uid
        self.proc_root = os.path.abspath(proc_root)
        self.target_pid = target_pid
        self.require_portmapper = require_portmapper

    def _matching_pids(self):
        matches=[]
        names=os.listdir(self.proc_root) if self.target_pid is None else [str(self.target_pid)]
        for name in names:
            if not name.isdigit():
                continue
            p = Path(self.proc_root)/name
            try:
                if (p/'comm').read_text().strip()=='hpeesofde' and _status_uid((p/'status').read_text())==self.uid:
                    matches.append(int(name))
            except (FileNotFoundError, ProcessLookupError):
                continue
        return sorted(matches)

    def _read_identity(self, pid):
        p = Path(self.proc_root)/str(pid)
        ticks = _start_ticks((p/'stat').read_text())
        real_proc = self.proc_root == os.path.abspath('/proc')
        if real_proc or (p/'cwd').is_symlink():
            cwd = os.path.realpath(os.readlink(str(p/'cwd')))
        else:
            cwd = os.path.realpath((p/'cwd').read_text().strip())
        exe = os.path.realpath(os.readlink(str(p/'exe'))) if real_proc else None
        direct = {}
        if self.require_portmapper:
            tokens = (p/'cmdline').read_bytes().decode('utf-8','replace').split('\0')
            port = _portmapper(tokens)
            library = _mapped_library(p/'maps')
            env = read_process_environment(self.proc_root,pid)
            direct = dict(portmapper=port,library=library,library_sha256=sha256_file(library),
                          loader_components=sanitize_loader_path(env.get('LD_LIBRARY_PATH','')))
        if _start_ticks((p/'stat').read_text()) != ticks or _status_uid((p/'status').read_text())!=self.uid:
            raise SessionChanged('process changed during discovery')
        return AdsIdentity(self.ads_user,self.uid,pid,ticks,cwd,executable=exe,**direct)

    def locate(self):
        matches=self._matching_pids()
        if not matches:
            raise SessionNotFound('no selected ADS hpeesofde process')
        if len(matches)!=1:
            raise MultipleSessions('expected one ADS hpeesofde process, found {}'.format(len(matches)))
        return self._read_identity(matches[0])

    def validate(self, expected):
        current=self.locate()
        if current.stable_tuple()!=expected.stable_tuple():
            raise SessionChanged('ADS identity changed during the job')
        return current
