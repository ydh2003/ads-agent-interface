import os
from types import SimpleNamespace
import unittest
from unittest import mock

from ads_bridge_lite.backends import atspi


class AtspiTests(unittest.TestCase):
    def test_selects_ads_pid_and_dispatches_the_exact_menu_action(self):
        pid = 32046
        session_address = "unix:path=/tmp/session-bus"
        accessibility_address = "unix:path=/tmp/accessibility-bus"
        replies = [
            b"(true,)\n",
            b"('unix:path=/tmp/accessibility-bus',)\n",
            b"([(':1.4', objectpath '/other'), (':1.6', '/ads')],)\n",
            b"(uint32 32040,)\n",
            b"(uint32 32046,)\n",
            b"([(':1.6', objectpath '/main')],)\n",
            b"(<\'Advanced Design System 2017 (Main)\'>,)\n",
            b"([(':1.6', objectpath '/menu')],)\n",
            b"(<\'ADS Bridge\'>,)\n",
            b"([(':1.6', objectpath '/popup')],)\n",
            b"(<''>,)\n",
            b"([(':1.6', objectpath '/request')],)\n",
            b"(<\'Process ADS Bridge Request\'>,)\n",
            b"(<1>,)\n",
            b"(true,)\n",
        ]
        with mock.patch.dict(os.environ, {"DISPLAY": ":91", "XAUTHORITY": "/tmp/Xauthority"}, clear=True):
            with mock.patch.object(atspi.shutil, "which", return_value="/usr/bin/gdbus"):
                with mock.patch.object(atspi.subprocess, "check_output", side_effect=replies) as call:
                    trigger = atspi.prepare_atspi_trigger(
                        pid, {"DBUS_SESSION_BUS_ADDRESS": session_address}, 2,
                    )
                    self.assertEqual(14, call.call_count)
                    trigger(SimpleNamespace(ads_pid=pid), 2)

        self.assertEqual(call.call_args_list[0][1]["env"]["DBUS_SESSION_BUS_ADDRESS"], session_address)
        command = call.call_args[0][0]
        self.assertEqual(command[-6:], [
            ":1.6", "--object-path", "/request", "--method", "org.a11y.atspi.Action.DoAction", "0",
        ])
        environment = call.call_args[1]["env"]
        self.assertEqual(environment["DBUS_SESSION_BUS_ADDRESS"], accessibility_address)
        self.assertNotIn("DISPLAY", environment)
        self.assertNotIn("XAUTHORITY", environment)

    def test_lookup_does_not_start_an_unregistered_accessibility_service(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch.object(atspi.shutil, "which", return_value="/usr/bin/gdbus"):
                with mock.patch.object(atspi.subprocess, "check_output", return_value=b"(false,)") as call:
                    with self.assertRaisesRegex(atspi.AtspiUnavailable, "not running"):
                        atspi.prepare_atspi_trigger(32046, {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/tmp/bus"}, 2)
        self.assertEqual(1, call.call_count)
        self.assertIn("org.freedesktop.DBus.NameHasOwner", call.call_args[0][0])
