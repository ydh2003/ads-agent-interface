"""Provision the identity-bound files used by the ADS-resident AEL relay."""

from __future__ import print_function

import ctypes
import json
import os
import pkgutil
import shutil
import stat
import time

from .backends.relay import inspect_relay
from .session import read_process_environment


class RelayInstallError(RuntimeError):
    pass


def check_x11_runtime():
    """Fail early when the host lacks the qualified X11 relay dependencies."""
    missing_tools = [
        name for name in ("xwininfo", "xprop") if shutil.which(name) is None
    ]
    if missing_tools:
        raise RelayInstallError(
            "missing X11 relay command(s): {0}".format(
                ",".join(missing_tools)
            )
        )
    missing_libraries = []
    for name in ("libX11.so.6", "libXtst.so.6"):
        try:
            ctypes.CDLL(name)
        except OSError:
            missing_libraries.append(name)
    if missing_libraries:
        raise RelayInstallError(
            "missing X11 relay library/libraries: {0}".format(
                ",".join(missing_libraries)
            )
        )


def _ael_string(value):
    if not isinstance(value, str) or "\n" in value or "\r" in value:
        raise RelayInstallError("relay path is not a valid one-line AEL string")
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _directory(path, private=False):
    path = os.path.realpath(path)
    if os.path.exists(path) and not os.path.isdir(path):
        raise RelayInstallError("relay directory path is not a directory")
    if not os.path.isdir(path):
        os.makedirs(path, 0o700)
    if private and hasattr(os, "getuid"):
        metadata = os.stat(path)
        if metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) & 0o077:
            raise RelayInstallError("relay directory must be owned and private: {}".format(path))
    return path


def _atomic_write(path, content, mode=0o600):
    path = os.path.realpath(path)
    parent = _directory(os.path.dirname(path))
    temporary = os.path.join(
        parent,
        ".{0}.tmp.{1}".format(os.path.basename(path), os.getpid()),
    )
    try:
        with open(temporary, "w") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    return path


def _bootstrap_template():
    raw = pkgutil.get_data(
        "ads_bridge_lite", "templates/relay_bootstrap.ael.in"
    )
    if raw is None:
        raise RelayInstallError("packaged relay bootstrap template is missing")
    return raw.decode("utf-8")


def _resolve_x11(identity, proc_root, display=None, xauthority=None):
    environment = read_process_environment(proc_root, identity.pid)
    display = display or environment.get("DISPLAY")
    if not display or not display.startswith(":"):
        raise RelayInstallError(
            "target ADS has no usable DISPLAY; pass --display explicitly"
        )
    if xauthority is None:
        xauthority = environment.get("XAUTHORITY")
    if xauthority:
        xauthority = os.path.realpath(xauthority)
        if not os.path.isfile(xauthority):
            raise RelayInstallError("selected Xauthority file does not exist")
    return display, xauthority


def _check_current_user(identity):
    if hasattr(os, "getuid") and os.getuid() != identity.uid:
        raise RelayInstallError(
            "install-relay must run as the same user that owns ADS"
        )


def provision_relay(
    identity,
    proc_root,
    runtime_dir,
    manifest_path,
    display=None,
    xauthority=None,
    menu_x=375,
    menu_y=10,
):
    """Render bootstrap and manifest files for one exact ADS identity."""
    _check_current_user(identity)
    if int(menu_x) < 0 or int(menu_y) < 0:
        raise RelayInstallError("relay menu coordinates must be non-negative")
    display, xauthority = _resolve_x11(
        identity, proc_root, display=display, xauthority=xauthority
    )
    runtime_dir = _directory(runtime_dir, private=True)
    relay_root = _directory(os.path.join(runtime_dir, "relay"), private=True)
    identity_dir = _directory(
        os.path.join(
            relay_root,
            "{0}-{1}".format(identity.pid, identity.start_ticks),
        ),
        private=True,
    )
    request_path = os.path.join(identity_dir, "request.ready")
    ready_path = os.path.join(identity_dir, "relay.ready")
    bootstrap_path = os.path.join(identity_dir, "relay_bootstrap.ael")

    template = _bootstrap_template()
    bootstrap = template.replace(
        "__REQUEST_FILE__", _ael_string(request_path)
    ).replace(
        "__READY_FILE__", _ael_string(ready_path)
    ).replace(
        "__ADS_START_TICKS__", str(identity.start_ticks)
    )
    _atomic_write(bootstrap_path, bootstrap)

    manifest = {
        "protocol": "ads-bridge-relay-v1",
        "transport": "x11-menu-file-queue",
        "ads_pid": identity.pid,
        "ads_start_ticks": identity.start_ticks,
        "request_path": request_path,
        "ready_path": ready_path,
        "display": display,
        "xauthority": xauthority,
        "menu_x": int(menu_x),
        "menu_y": int(menu_y),
    }
    manifest_path = _atomic_write(
        manifest_path,
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
    )
    return {
        "bootstrap_path": bootstrap_path,
        "manifest_path": manifest_path,
        "request_path": request_path,
        "ready_path": ready_path,
        "display": display,
        "xauthority": xauthority,
    }


def wait_for_relay(locator, identity, manifest_path, timeout_seconds):
    """Wait until the bootstrap publishes a ready marker for this identity."""
    deadline = time.time() + timeout_seconds
    while True:
        locator.validate(identity)
        inspection = inspect_relay(manifest_path, identity)
        if inspection.ready:
            return inspection
        if time.time() >= deadline:
            raise RelayInstallError(
                "relay did not become ready before the install timeout: {0}".format(
                    inspection.reason
                )
            )
        time.sleep(0.1)
