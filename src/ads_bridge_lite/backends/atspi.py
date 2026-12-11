"""Activate the ADS Relay menu through the desktop accessibility bus."""

import ast
from collections import deque
import os
import shutil
import subprocess
import time

from .relay import RelayError, is_ads_main_window


DBUS = ("org.freedesktop.DBus", "/org/freedesktop/DBus")
A11Y = ("org.a11y.Bus", "/org/a11y/bus")
DESKTOP = ("org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root")
ACCESSIBLE = "org.a11y.atspi.Accessible"
ACTION = "org.a11y.atspi.Action"
PROPERTIES_GET = "org.freedesktop.DBus.Properties.Get"


class AtspiUnavailable(RelayError):
    """No AT-SPI action was selected and no job has been dispatched."""


class _Bus:
    def __init__(self, address, deadline):
        if not address or not all(part.startswith("unix:") for part in address.split(";")):
            raise AtspiUnavailable("no local D-Bus address for the selected ADS session")
        self.deadline = deadline
        self.environment = os.environ.copy()
        for key in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "LD_LIBRARY_PATH"):
            self.environment.pop(key, None)
        self.environment["DBUS_SESSION_BUS_ADDRESS"] = address

    def call(self, target, method, *args, timeout=None):
        if timeout is None:
            timeout = self.deadline - time.monotonic()
        if timeout <= 0:
            raise AtspiUnavailable("AT-SPI lookup timed out")
        destination, path = target
        try:
            result = subprocess.check_output(
                ["gdbus", "call", "--session", "--dest", destination, "--object-path", path,
                 "--method", method] + list(args),
                env=self.environment, stderr=subprocess.STDOUT, timeout=timeout,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise AtspiUnavailable("AT-SPI call failed for {0}".format(method)) from exc
        return result.decode("utf-8", "replace").strip()

    def children(self, target):
        response = self.call(target, ACCESSIBLE + ".GetChildren")
        values = _literal(response.replace("objectpath ", "").replace("@a(so) ", ""))
        if not isinstance(values, tuple) or len(values) != 1 or not isinstance(values[0], list):
            raise AtspiUnavailable("unexpected AT-SPI children response")
        return values[0]

    def property(self, target, interface, name):
        response = self.call(target, PROPERTIES_GET, interface, name)
        if not response.startswith("(<") or not response.endswith(">,)"):
            raise AtspiUnavailable("unexpected AT-SPI property response")
        return _literal(response[2:-3])


def _literal(response):
    try:
        return ast.literal_eval(response)
    except (SyntaxError, ValueError) as exc:
        raise AtspiUnavailable("unexpected AT-SPI D-Bus response") from exc


def _application_for_pid(bus, pid):
    for destination, path in bus.children(DESKTOP):
        try:
            response = bus.call(DBUS, "org.freedesktop.DBus.GetConnectionUnixProcessID", destination)
        except AtspiUnavailable:
            # The accessibility registry can still list an application that just exited.
            continue
        if response == "(uint32 {0},)".format(pid):
            return destination, path
    raise AtspiUnavailable("ADS PID {0} is not registered on the AT-SPI bus".format(pid))


def _find_named_child(bus, parent, predicate, depth):
    queue = deque([(parent, 0)])
    while queue:
        node, level = queue.popleft()
        if level:
            name = bus.property(node, ACCESSIBLE, "Name")
            if isinstance(name, str) and predicate(name.replace("&", "")):
                return node
        if level < depth:
            queue.extend((child, level + 1) for child in bus.children(node) if child[0] == parent[0])
    raise AtspiUnavailable("could not find the ADS Relay action on the AT-SPI bus")


def prepare_atspi_trigger(pid, process_environment, timeout):
    if not shutil.which("gdbus"):
        raise AtspiUnavailable("AT-SPI requires gdbus")
    deadline = time.monotonic() + timeout
    address = os.environ.get("AT_SPI_BUS_ADDRESS") or process_environment.get("AT_SPI_BUS_ADDRESS")
    if not address:
        session_address = process_environment.get("DBUS_SESSION_BUS_ADDRESS") or os.environ.get(
            "DBUS_SESSION_BUS_ADDRESS"
        )
        session = _Bus(session_address, deadline)
        if session.call(DBUS, "org.freedesktop.DBus.NameHasOwner", A11Y[0]) != "(true,)":
            raise AtspiUnavailable("AT-SPI is not running in the selected ADS desktop session")
        address, = _literal(session.call(A11Y, A11Y[0] + ".GetAddress"))

    bus = _Bus(address, deadline)
    app = _application_for_pid(bus, pid)
    main = _find_named_child(bus, app, is_ads_main_window, depth=1)
    menu = _find_named_child(bus, main, lambda name: name == "ADS Bridge", depth=4)
    item = _find_named_child(bus, menu, lambda name: name == "Process ADS Bridge Request", depth=2)
    if bus.property(item, ACTION, "NActions") != 1:
        raise AtspiUnavailable("the ADS Relay menu item does not have a unique AT-SPI action")

    def trigger(endpoint, timeout):
        if endpoint.ads_pid != pid:
            raise RelayError("AT-SPI target does not match the relay ADS PID")
        try:
            accepted = bus.call(item, ACTION + ".DoAction", "0", timeout=timeout)
        except AtspiUnavailable as exc:
            raise RelayError("AT-SPI dispatch failed; check the job result before retrying") from exc
        if accepted != "(true,)":
            raise RelayError("AT-SPI did not confirm the ADS Relay action")

    return trigger
