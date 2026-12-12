"""Identity-bound single-request relay with AT-SPI or a guarded X11 trigger."""
import ctypes as c
from contextlib import contextmanager
import json
import os
import re
import subprocess
import tempfile
import time
from types import SimpleNamespace

PROTOCOL = 'ads-bridge-relay-v1'


class RelayError(RuntimeError):
    pass


def _private(path,identity):
    metadata=os.stat(path)
    if hasattr(os,'getuid') and (os.getuid()!=identity.uid or metadata.st_uid!=identity.uid or metadata.st_mode & 0o077):
        raise RelayError('expected private relay files owned by the ADS user')


def load_endpoint(manifest_path,identity):
    _private(manifest_path,identity)
    with open(manifest_path) as stream:
        data=json.load(stream)
    if data.get('protocol')!=PROTOCOL or data.get('transport')!='x11-menu-file-queue':
        raise RelayError('unexpected relay protocol')
    if (data.get('ads_pid'),data.get('ads_start_ticks'))!=(identity.pid,identity.start_ticks):
        raise RelayError('manifest belongs to a different ADS process')
    if not re.fullmatch(r':[0-9]+(?:\.[0-9]+)?',data['display']):
        raise RelayError('expected a local display')
    request,ready=(os.path.realpath(data[key]) for key in ('request_path','ready_path'))
    folder=os.path.dirname(request)
    if folder!=os.path.dirname(ready) or request==ready:
        raise RelayError('invalid queue paths')
    _private(folder,identity)
    auth=data.get('xauthority')
    if auth and not os.path.isfile(auth):
        raise RelayError('Xauthority not found')
    return SimpleNamespace(ads_pid=identity.pid,ads_start_ticks=identity.start_ticks,
        request_path=request, ready_path=ready,display=data['display'],xauthority=auth,
        menu_x=data.get('menu_x',375),menu_y=data.get('menu_y',10))


def _ready_marker_matches(endpoint):
    try:
        with open(endpoint.ready_path) as stream:
            fields=dict(line.strip().split('=',1) for line in stream if '=' in line)
    except (OSError,UnicodeError):
        return False
    return (fields.get('ADS_PID')==str(endpoint.ads_pid) and
            fields.get('ADS_START_TICKS')==str(endpoint.ads_start_ticks) and fields.get('RELAY_READY')=='PASS')


def inspect_relay(manifest_path,identity):
    configured=os.path.isfile(manifest_path)
    info=SimpleNamespace(configured=configured,ready=False,endpoint=None,reason='manifest-not-found')
    if configured:
        try:
            info.endpoint=load_endpoint(manifest_path,identity)
            info.ready=_ready_marker_matches(info.endpoint)
            info.reason='ready' if info.ready else 'ready-marker-mismatch'
        except (OSError,ValueError,TypeError,KeyError,RelayError) as exc:
            info.reason=str(exc)
    return info


# Only the X11 fallback uses libX11/XTest. Keep native fields aligned on Linux x86_64.
Int,UInt,Long,Window,Display=c.c_int,c.c_uint,c.c_long,c.c_ulong,c.c_void_p


class _Attributes(c.Structure):
    _fields_=[('x',Int),('y',Int),('width',Int),('height',Int),('border',Int),('depth',Int),
              ('visual',Display),('root',Window),('class_',Int),('bit_gravity',Int),('win_gravity',Int),
              ('backing_store',Int),('planes',Window),('pixel',Window),('save_under',Int),('colormap',Window),
              ('installed',Int),('state',Int),('all_masks',Long),('your_mask',Long),('no_propagate',Long),
              ('override_redirect',Int),('screen',Display)]


_HEADER=[('type',Int),('serial',Window),('send_event',Int),('display',Display),('window',Window)]


class _Client(c.Structure):
    _fields_=_HEADER+[('message_type',Window),('format',Int),('data',Long*5)]


class _Button(c.Structure):
    _fields_=_HEADER+[('root',Window),('subwindow',Window),('time',Window),('x',Int),('y',Int),
                      ('x_root',Int),('y_root',Int),('state',UInt),('button',UInt),('same_screen',Int)]


class _Event(c.Union):
    _fields_=[('client',_Client),('button',_Button),('pad',Long*24)]


@contextmanager
def _display(endpoint):
    lib=c.CDLL('libX11.so.6')
    lib.XOpenDisplay.argtypes=[c.c_char_p]
    lib.XOpenDisplay.restype=Display
    lib.XCloseDisplay.argtypes=[Display]
    lib.XSendEvent.argtypes=[Display,Window,Int,Long,c.POINTER(_Event)]
    old=os.environ.get('XAUTHORITY')
    if endpoint.xauthority:
        os.environ['XAUTHORITY']=endpoint.xauthority
    try:
        d=lib.XOpenDisplay(endpoint.display.encode('ascii'))
    finally:
        if old is None:
            os.environ.pop('XAUTHORITY',None)
        else:
            os.environ['XAUTHORITY']=old
    if not d:
        raise RelayError('cannot open relay display')
    try:
        yield lib,d
    finally:
        lib.XCloseDisplay(d)


def _query(endpoint,*argv):
    env=dict(os.environ, DISPLAY=endpoint.display, LC_ALL='C')
    if endpoint.xauthority:
        env['XAUTHORITY']=endpoint.xauthority
    return subprocess.check_output(argv,env=env,stderr=subprocess.STDOUT,timeout=5).decode('utf-8','replace')


def _window_ids(endpoint,predicate):
    result=[]
    for line in _query(endpoint,'xwininfo','-root','-tree').splitlines():
        match=re.match(r'\s*(0x[0-9A-Fa-f]+)\s+"([^"]*)"',line)
        if not match or not predicate(match.group(2)):
            continue
        wid=match.group(1)
        try:
            owner=_query(endpoint,'xprop','-id',wid,'_NET_WM_PID')
            if not re.search(r'=\s*{}\s*$'.format(endpoint.ads_pid),owner):
                continue
            if 'Map State: IsViewable' in _query(endpoint,'xwininfo','-id',wid):
                result.append(int(wid,16))
        except subprocess.CalledProcessError:
            continue
    return result


def _active_x11_window(endpoint):
    data=_query(endpoint,'xprop','-root','_NET_ACTIVE_WINDOW')
    match=re.search(r'window id #\s*(0x[0-9a-fA-F]+)\s*$',data)
    return int(match.group(1),16) if match else None


def _request_x11_activation(endpoint,window_id,active_window):
    with _display(endpoint) as (lib,d):
        lib.XDefaultRootWindow.argtypes=[Display]
        lib.XDefaultRootWindow.restype=Window
        lib.XInternAtom.argtypes=[Display,c.c_char_p,Int]
        lib.XInternAtom.restype=Window
        event=_Event()
        event.client.type=33
        event.client.display=d
        event.client.window=window_id
        event.client.message_type=lib.XInternAtom(d,b'_NET_ACTIVE_WINDOW',0)
        event.client.format=32
        event.client.data[0]=2
        event.client.data[2]=active_window
        if not lib.XSendEvent(d,lib.XDefaultRootWindow(d),0,(1<<19)|(1<<20),c.byref(event)):
            raise RelayError('cannot request X11 activation')


def _x11_click(endpoint,window_id,x,y,direct_event=False):
    with _display(endpoint) as (lib,d):
        lib.XGetWindowAttributes.argtypes=[Display,Window,c.POINTER(_Attributes)]
        lib.XRaiseWindow.argtypes=[Display,Window]
        lib.XSetInputFocus.argtypes=[Display,Window,Int,Window]
        lib.XWarpPointer.argtypes=[Display,Window,Window,Int,Int,UInt,UInt,Int,Int]
        lib.XSync.argtypes=[Display,Int]
        a=_Attributes()
        if not lib.XGetWindowAttributes(d,window_id,c.byref(a)) or a.state!=2:
            raise RelayError('target window not viewable')
        x=a.width//2 if x is None else x
        y=a.height//2 if y is None else y
        if not (0<=x<a.width and 0<=y<a.height):
            raise RelayError('click outside target')
        lib.XRaiseWindow(d,window_id)
        if not direct_event:
            lib.XSetInputFocus(d,window_id,1,0)
        lib.XWarpPointer(d,0,window_id,0,0,0,0,x,y)
        lib.XSync(d,0)
        time.sleep(.15)
        if direct_event:
            event=_Event()
            b=event.button
            b.send_event,b.display,b.window,b.root=1,d,window_id,a.root
            b.x,b.y,b.x_root,b.y_root=x,y,a.x+x,a.y+y
            b.button,b.same_screen=1,1
            for kind,mask in ((4,1<<2),(5,1<<3)):
                b.type=kind
                if not lib.XSendEvent(d,window_id,1,mask,c.byref(event)):
                    raise RelayError('X11 menu dispatch failed')
        else:
            xtst=c.CDLL('libXtst.so.6')
            xtst.XTestFakeButtonEvent.argtypes=[Display,UInt,Int,Window]
            for pressed in (1,0):
                if not xtst.XTestFakeButtonEvent(d,1,pressed,0):
                    raise RelayError('X11 button failed')
        lib.XSync(d,0)
        time.sleep(.15)


def is_ads_main_window(title):
    return title.startswith('Advanced Design System ') and title.endswith('(Main)')


def _trigger_x11_menu(endpoint,timeout):
    if _window_ids(endpoint,lambda title:title=='Get Started'):
        raise RelayError('dismiss Get Started before dispatch')
    main_windows=_window_ids(endpoint,is_ads_main_window)
    if len(main_windows)!=1:
        raise RelayError('expected one ADS Main window')
    popup=lambda title:title=='ADS'
    if _window_ids(endpoint,popup):
        raise RelayError('pre-existing ADS popup; inspect it before dispatch')
    main=main_windows[0]
    previous=_active_x11_window(endpoint)
    switch=previous is not None and previous!=main
    try:
        if switch:
            _request_x11_activation(endpoint,main,previous)
            deadline=time.monotonic()+timeout
            while _active_x11_window(endpoint)!=main:
                if time.monotonic()>=deadline:
                    raise RelayError('X11 window manager did not activate ADS Main')
                time.sleep(.05)
        _x11_click(endpoint,main,endpoint.menu_x,endpoint.menu_y)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            candidates=_window_ids(endpoint,popup)
            if len(candidates)==1:
                _x11_click(endpoint,candidates[0],None,None,direct_event=True)
                return
            if len(candidates)>1:
                raise RelayError('ambiguous ADS popup')
            time.sleep(.05)
        raise RelayError('ADS Bridge menu popup did not appear')
    finally:
        if switch and previous:
            try:
                if _active_x11_window(endpoint)==main:
                    _request_x11_activation(endpoint,previous,main)
            except (OSError,RelayError,subprocess.SubprocessError):
                pass


class ResidentRelayTransport:
    def __init__(self,endpoint,timeout,trigger=_trigger_x11_menu,trigger_name='x11'):
        self.endpoint=endpoint
        self.timeout=timeout
        self.trigger=trigger
        self.trigger_name=trigger_name

    def send(self,command):
        ep=self.endpoint
        if not _ready_marker_matches(ep):
            raise RelayError('relay ready marker changed')
        if not command.startswith('AEL load(') or not command.endswith(');'):
            raise RelayError('expected a single load command')
        job=json.loads(command[len('AEL load('):-2])
        if not os.path.isabs(job) or not os.path.isfile(job) or '\r' in job or '\n' in job:
            raise RelayError('invalid relay job path')
        with tempfile.NamedTemporaryFile(mode='w',dir=os.path.dirname(ep.request_path),delete=False) as f:
            temp=f.name
            f.write(job)
        try:
            try:
                os.link(temp,ep.request_path)
            except FileExistsError as exc:
                raise RelayError('relay already has a pending request') from exc
            try:
                self.trigger(ep,self.timeout)
                deadline=time.monotonic()+self.timeout
                while os.path.exists(ep.request_path):
                    if time.monotonic()>=deadline:
                        raise RelayError('request not consumed; check before retry')
                    time.sleep(.05)
            finally:
                try:
                    if os.path.samefile(temp,ep.request_path):
                        os.unlink(ep.request_path)
                except FileNotFoundError:
                    pass
        finally:
            os.unlink(temp)
        return SimpleNamespace(wait_mode='result-file',terminal_payload=self.trigger_name+'-menu-file-queue-consumed',
                               terminal_type=None,send_result=1,wait_result=None)
