"""Deliver an AEL job to the selected ADS GUI through its X11 menu."""

from __future__ import print_function

import ctypes
import json
import os
import re
import stat
import subprocess
import tempfile
import time
from contextlib import contextmanager


PROTOCOL = "ads-bridge-relay-v1"


class _XWindowAttributes(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("width", ctypes.c_int),
        ("height", ctypes.c_int),
        ("border_width", ctypes.c_int),
        ("depth", ctypes.c_int),
        ("visual", ctypes.c_void_p),
        ("root", ctypes.c_ulong),
        ("window_class", ctypes.c_int),
        ("bit_gravity", ctypes.c_int),
        ("win_gravity", ctypes.c_int),
        ("backing_store", ctypes.c_int),
        ("backing_planes", ctypes.c_ulong),
        ("backing_pixel", ctypes.c_ulong),
        ("save_under", ctypes.c_int),
        ("colormap", ctypes.c_ulong),
        ("map_installed", ctypes.c_int),
        ("map_state", ctypes.c_int),
        ("all_event_masks", ctypes.c_long),
        ("your_event_mask", ctypes.c_long),
        ("do_not_propagate_mask", ctypes.c_long),
        ("override_redirect", ctypes.c_int),
        ("screen", ctypes.c_void_p),
    ]


class _XButtonEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("root", ctypes.c_ulong),
        ("subwindow", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("x_root", ctypes.c_int),
        ("y_root", ctypes.c_int),
        ("state", ctypes.c_uint),
        ("button", ctypes.c_uint),
        ("same_screen", ctypes.c_int),
    ]


class _XClientMessageEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("message_type", ctypes.c_ulong),
        ("format", ctypes.c_int),
        ("data", ctypes.c_long * 5),
    ]


class _XEvent(ctypes.Union):
    _fields_ = [("client", _XClientMessageEvent), ("pad", ctypes.c_long * 24)]


class RelayError(RuntimeError):
    pass


class RelayEndpoint(object):
    def __init__(self, identity, request_path, ready_path, display, xauthority, menu_x, menu_y):
        self.ads_pid = identity.pid
        self.ads_start_ticks = identity.start_ticks
        self.request_path = request_path
        self.ready_path = ready_path
        self.display = display
        self.xauthority = xauthority
        self.menu_x = menu_x
        self.menu_y = menu_y


def load_endpoint(manifest_path, identity):
    if hasattr(os, "getuid") and os.getuid() != identity.uid:
        raise RelayError("relay commands must run as the owner of ADS")
    metadata = os.stat(manifest_path)
    if hasattr(os, "getuid") and (metadata.st_uid != identity.uid or metadata.st_mode & 0o077):
        raise RelayError("relay manifest must be private and owned by the ADS user")
    with open(manifest_path, "r") as stream:
        data = json.load(stream)
    if (data.get("protocol") != PROTOCOL
            or data.get("transport") != "x11-menu-file-queue"):
        raise RelayError("expected an X11 relay manifest")
    if (data.get("ads_pid"), data.get("ads_start_ticks")) != (identity.pid, identity.start_ticks):
        raise RelayError("relay manifest belongs to a different ADS process")
    display = data.get("display")
    if not isinstance(display, str) or not re.fullmatch(r":[0-9]+(?:\.[0-9]+)?", display):
        raise RelayError("expected a local X11 display")
    request_path = os.path.realpath(data["request_path"])
    ready_path = os.path.realpath(data["ready_path"])
    queue_dir = os.path.dirname(request_path)
    if queue_dir != os.path.dirname(ready_path) or request_path == ready_path:
        raise RelayError("relay request and ready marker must use distinct files in the same directory")
    queue = os.stat(queue_dir)
    if hasattr(os, "getuid") and (queue.st_uid != identity.uid or stat.S_IMODE(queue.st_mode) & 0o077):
        raise RelayError("relay queue must be private and owned by the ADS user")
    xauthority = data.get("xauthority")
    if xauthority and not os.path.isfile(xauthority):
        raise RelayError("relay Xauthority file does not exist")
    return RelayEndpoint(
        identity, request_path, ready_path, display, xauthority,
        data.get("menu_x", 375), data.get("menu_y", 10),
    )


def inspect_relay(manifest_path, identity):
    if not os.path.isfile(manifest_path):
        return RelayInspection(False, False, reason="manifest-not-found")
    try:
        endpoint = load_endpoint(manifest_path, identity)
    except (OSError, ValueError, TypeError, KeyError, RelayError) as exc:
        return RelayInspection(True, False, reason=str(exc))
    if not _ready_marker_matches(endpoint):
        return RelayInspection(True, False, endpoint=endpoint, reason="ready-marker-mismatch")
    return RelayInspection(True, True, endpoint=endpoint, reason="ready")


class RelayInspection(object):
    __slots__ = ("configured", "ready", "endpoint", "reason")

    def __init__(self, configured, ready, endpoint=None, reason=""):
        self.configured = configured
        self.ready = ready
        self.endpoint = endpoint
        self.reason = reason


class RelayTransportResult(object):
    __slots__ = (
        "send_result",
        "terminal_type",
        "terminal_payload",
        "wait_mode",
        "wait_result",
    )

    def __init__(self, terminal_payload=""):
        self.send_result = 1
        self.terminal_type = None
        self.terminal_payload = terminal_payload
        self.wait_mode = "result-file"
        self.wait_result = None


def _ready_marker_matches(endpoint):
    try:
        with open(endpoint.ready_path, "r") as stream:
            fields = {}
            for line in stream:
                key, separator, value = line.strip().partition("=")
                if separator:
                    fields[key] = value
    except (IOError, OSError):
        return False
    return (
        fields.get("ADS_PID") == str(endpoint.ads_pid)
        and fields.get("ADS_START_TICKS") == str(endpoint.ads_start_ticks)
        and fields.get("RELAY_READY") == "PASS"
    )


def _x11_environment(endpoint):
    environment = os.environ.copy()
    environment["DISPLAY"] = endpoint.display
    if endpoint.xauthority:
        environment["XAUTHORITY"] = endpoint.xauthority
    return environment


@contextmanager
def _x11_display(x11, endpoint):
    x11.XOpenDisplay.argtypes = (ctypes.c_char_p,)
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XCloseDisplay.argtypes = (ctypes.c_void_p,)
    prior_xauthority = os.environ.get("XAUTHORITY")
    if endpoint.xauthority:
        os.environ["XAUTHORITY"] = endpoint.xauthority
    try:
        display = x11.XOpenDisplay(endpoint.display.encode("ascii"))
    finally:
        if endpoint.xauthority:
            if prior_xauthority is None:
                os.environ.pop("XAUTHORITY", None)
            else:
                os.environ["XAUTHORITY"] = prior_xauthority
    if not display:
        raise RelayError("cannot open relay X11 display")
    try:
        yield display
    finally:
        x11.XCloseDisplay(display)


def _window_ids(endpoint, title_pattern):
    try:
        output = subprocess.check_output(
            ["xwininfo", "-root", "-tree"],
            env=_x11_environment(endpoint),
            stderr=subprocess.STDOUT,
        ).decode("utf-8", "replace")
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RelayError("cannot enumerate ADS X11 windows: {0}".format(exc))
    matches = []
    for line in output.splitlines():
        match = re.search(r'^\s*(0x[0-9a-fA-F]+)\s+"([^"]*)"', line)
        if not match or not title_pattern(match.group(2)):
            continue
        window_id = match.group(1)
        try:
            properties = subprocess.check_output(
                ["xprop", "-id", window_id, "_NET_WM_PID"],
                env=_x11_environment(endpoint),
                stderr=subprocess.STDOUT,
            ).decode("ascii", "replace")
        except (OSError, subprocess.CalledProcessError):
            continue
        if not re.search(r"=\s*{0}\s*$".format(endpoint.ads_pid), properties):
            continue
        try:
            details = subprocess.check_output(
                ["xwininfo", "-id", window_id],
                env=_x11_environment(endpoint),
                stderr=subprocess.STDOUT,
            ).decode("utf-8", "replace")
        except (OSError, subprocess.CalledProcessError):
            continue
        if "Map State: IsViewable" in details:
            matches.append(int(window_id, 16))
    return matches


def _active_x11_window(endpoint):
    try:
        output = subprocess.check_output(
            ["xprop", "-root", "_NET_ACTIVE_WINDOW"],
            env=_x11_environment(endpoint),
            stderr=subprocess.STDOUT,
        ).decode("ascii", "replace")
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RelayError("cannot read active X11 window: {0}".format(exc))
    match = re.search(r"window id #\s*(0x[0-9a-fA-F]+)\s*$", output)
    return int(match.group(1), 16) if match else None


def _request_x11_activation(endpoint, window_id, active_window):
    # XRaiseWindow only raises the client inside its frame under a reparenting WM.
    x11 = ctypes.CDLL("libX11.so.6")
    with _x11_display(x11, endpoint) as display:
        x11.XDefaultRootWindow.argtypes = (ctypes.c_void_p,)
        x11.XDefaultRootWindow.restype = ctypes.c_ulong
        x11.XInternAtom.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int)
        x11.XInternAtom.restype = ctypes.c_ulong
        x11.XSendEvent.argtypes = (
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long,
            ctypes.POINTER(_XEvent),
        )
        event = _XEvent()
        event.client.type = 33  # ClientMessage
        event.client.display = display
        event.client.window = window_id
        event.client.message_type = x11.XInternAtom(display, b"_NET_ACTIVE_WINDOW", 0)
        event.client.format = 32
        event.client.data[0] = 2  # Pager source indication for a user-directed activation.
        event.client.data[2] = active_window
        root = x11.XDefaultRootWindow(display)
        substructure_events = (1 << 19) | (1 << 20)
        if not x11.XSendEvent(display, root, 0, substructure_events, ctypes.byref(event)):
            raise RelayError("cannot request X11 window activation")


def _x11_click(endpoint, window_id, x, y, direct_event=False):
    x11 = ctypes.CDLL("libX11.so.6")
    xtst = ctypes.CDLL("libXtst.so.6")
    x11.XRaiseWindow.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
    x11.XSetInputFocus.argtypes = (
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_ulong,
    )
    x11.XGetWindowAttributes.argtypes = (
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(_XWindowAttributes),
    )
    x11.XWarpPointer.argtypes = (
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_int,
        ctypes.c_int,
    )
    x11.XSync.argtypes = (ctypes.c_void_p, ctypes.c_int)
    x11.XSendEvent.argtypes = (
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_long,
        ctypes.POINTER(_XButtonEvent),
    )
    xtst.XTestFakeButtonEvent.argtypes = (
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_int,
        ctypes.c_ulong,
    )
    with _x11_display(x11, endpoint) as display:
        attributes = _XWindowAttributes()
        if not x11.XGetWindowAttributes(
            display, window_id, ctypes.byref(attributes)
        ):
            raise RelayError("cannot read relay X11 target window")
        if x is None:
            x = attributes.width // 2
        if y is None:
            y = attributes.height // 2
        if not (0 <= x < attributes.width and 0 <= y < attributes.height):
            raise RelayError("relay X11 click is outside target window")
        x11.XRaiseWindow(display, window_id)
        if not direct_event:
            x11.XSetInputFocus(display, window_id, 1, 0)
        x11.XWarpPointer(display, 0, window_id, 0, 0, 0, 0, x, y)
        x11.XSync(display, 0)
        time.sleep(0.15)
        if direct_event:
            event = _XButtonEvent()
            event.send_event = 1
            event.display = display
            event.window = window_id
            event.root = attributes.root
            event.x = x
            event.y = y
            event.x_root = attributes.x + x
            event.y_root = attributes.y + y
            event.button = 1
            event.same_screen = 1
            event.type = 4
            if x11.XSendEvent(
                display, window_id, 1, 1 << 2, ctypes.byref(event)
            ) != 1:
                raise RelayError("relay X11 direct button press failed")
            event.type = 5
            if x11.XSendEvent(
                display, window_id, 1, 1 << 3, ctypes.byref(event)
            ) != 1:
                raise RelayError("relay X11 direct button release failed")
        else:
            if xtst.XTestFakeButtonEvent(display, 1, 1, 0) != 1:
                raise RelayError("relay X11 button press failed")
            if xtst.XTestFakeButtonEvent(display, 1, 0, 0) != 1:
                raise RelayError("relay X11 button release failed")
        x11.XSync(display, 0)
        time.sleep(0.15)


def _x11_press_key(endpoint, window_id, keysym):
    x11 = ctypes.CDLL("libX11.so.6")
    xtst = ctypes.CDLL("libXtst.so.6")
    x11.XRaiseWindow.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
    x11.XSetInputFocus.argtypes = (
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_ulong,
    )
    x11.XKeysymToKeycode.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
    x11.XKeysymToKeycode.restype = ctypes.c_uint
    x11.XSync.argtypes = (ctypes.c_void_p, ctypes.c_int)
    xtst.XTestFakeKeyEvent.argtypes = (
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_int,
        ctypes.c_ulong,
    )
    with _x11_display(x11, endpoint) as display:
        keycode = x11.XKeysymToKeycode(display, keysym)
        if not keycode:
            raise RelayError("cannot resolve relay X11 key")
        x11.XRaiseWindow(display, window_id)
        x11.XSetInputFocus(display, window_id, 1, 0)
        x11.XSync(display, 0)
        time.sleep(0.15)
        if xtst.XTestFakeKeyEvent(display, keycode, 1, 0) != 1:
            raise RelayError("relay X11 key press failed")
        if xtst.XTestFakeKeyEvent(display, keycode, 0, 0) != 1:
            raise RelayError("relay X11 key release failed")
        x11.XSync(display, 0)
        time.sleep(0.15)


def is_ads_main_window(title):
    return title.startswith("Advanced Design System ") and title.endswith("(Main)")


def _trigger_x11_menu(endpoint, timeout):
    get_started = _window_ids(endpoint, lambda title: title == "Get Started")
    if len(get_started) > 1:
        raise RelayError(
            "expected at most one ADS Get Started window, found {0}".format(
                len(get_started)
            )
        )
    if get_started:
        _x11_press_key(endpoint, get_started[0], 0xFF1B)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not _window_ids(
                endpoint, lambda title: title == "Get Started"
            ):
                break
            time.sleep(0.05)
        else:
            raise RelayError("ADS Get Started window did not close")
    main_windows = _window_ids(endpoint, is_ads_main_window)
    if len(main_windows) != 1:
        raise RelayError(
            "expected one ADS main X11 window, found {0}".format(
                len(main_windows)
            )
        )
    before = set(_window_ids(endpoint, lambda title: title == "ADS"))
    if len(before) == 1:
        _x11_click(endpoint, before.pop(), None, None, direct_event=True)
        return
    if len(before) > 1:
        raise RelayError(
            "expected at most one ADS Bridge menu popup, found {0}".format(
                len(before)
            )
        )
    main = main_windows[0]
    previous = _active_x11_window(endpoint)
    switch_focus = previous is not None and previous != main
    try:
        if switch_focus:
            _request_x11_activation(endpoint, main, previous)
            deadline = time.monotonic() + timeout
            while _active_x11_window(endpoint) != main:
                if time.monotonic() >= deadline:
                    raise RelayError("X11 window manager did not activate ADS Main")
                time.sleep(0.05)
        _x11_click(endpoint, main, endpoint.menu_x, endpoint.menu_y)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            candidates = _window_ids(endpoint, lambda title: title == "ADS")
            if len(candidates) == 1:
                _x11_click(endpoint, candidates[0], None, None, direct_event=True)
                return
            if len(candidates) > 1:
                raise RelayError(
                    "expected one ADS Bridge menu popup, found {0}".format(
                        len(candidates)
                    )
                )
            time.sleep(0.05)
        raise RelayError("ADS Bridge menu popup did not appear")
    finally:
        if switch_focus and previous:
            try:
                if _active_x11_window(endpoint) == main:
                    _request_x11_activation(endpoint, previous, main)
            except (OSError, RelayError):
                # A focus restoration failure must leave the job result intact.
                pass


class ResidentRelayTransport(object):
    def __init__(self, endpoint, timeout, trigger=_trigger_x11_menu, trigger_name="x11"):
        self.endpoint = endpoint
        self.timeout = timeout
        self.trigger = trigger
        self.trigger_name = trigger_name

    def send(self, command):
        endpoint = self.endpoint
        if not _ready_marker_matches(endpoint):
            raise RelayError("relay ready marker changed")
        prefix, suffix = 'AEL load(', ');'
        if not command.startswith(prefix) or not command.endswith(suffix):
            raise RelayError("relay accepts one AEL load command")
        job = json.loads(command[len(prefix):-len(suffix)])
        if not os.path.isabs(job) or not os.path.isfile(job) or "\n" in job or "\r" in job:
            raise RelayError("relay job must be an existing absolute path on a single line")
        with tempfile.NamedTemporaryFile(mode="w", dir=os.path.dirname(endpoint.request_path), delete=False) as stream:
            temporary = stream.name
            stream.write(job)
        try:
            try:
                os.link(temporary, endpoint.request_path)
            except FileExistsError:
                raise RelayError("relay already has a pending request")
            try:
                self.trigger(endpoint, self.timeout)
                deadline = time.monotonic() + self.timeout
                while os.path.exists(endpoint.request_path):
                    if time.monotonic() >= deadline:
                        raise RelayError("ADS did not consume the request before timeout")
                    time.sleep(0.05)
            finally:
                try:
                    if os.path.samefile(temporary, endpoint.request_path):
                        os.unlink(endpoint.request_path)
                except FileNotFoundError:
                    pass
        finally:
            os.unlink(temporary)
        return RelayTransportResult(
            terminal_payload="{0}-menu-file-queue-consumed".format(self.trigger_name)
        )
