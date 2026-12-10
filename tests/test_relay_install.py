import json
import os
import stat
import unittest
from unittest import mock

from ads_bridge_lite.relay_install import (
    check_x11_runtime,
    provision_relay,
    wait_for_relay,
)

from proc_fixture import create_ads_process
from temp_support import temporary_directory


class FakeIdentity(object):
    def __init__(self, uid=None):
        self.uid = os.getuid() if uid is None and hasattr(os, "getuid") else uid
        self.pid = 32046
        self.start_ticks = 777


class FakeLocator(object):
    def __init__(self):
        self.validations = 0

    def validate(self, identity):
        self.validations += 1
        return identity


class RelayInstallTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = temporary_directory()
        self.root = self.temporary_directory.name
        self.proc_root = os.path.join(self.root, "proc")
        create_ads_process(
            self.proc_root,
            os.path.join(self.root, "assets"),
            uid=os.getuid() if hasattr(os, "getuid") else 1000,
        )
        self.runtime_dir = os.path.join(self.root, "runtime")
        self.manifest_path = os.path.join(self.root, "config", "relay.json")
        self.identity = FakeIdentity(
            os.getuid() if hasattr(os, "getuid") else 1000
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def _provision(self):
        return provision_relay(
            identity=self.identity,
            proc_root=self.proc_root,
            runtime_dir=self.runtime_dir,
            manifest_path=self.manifest_path,
        )

    def test_provisions_identity_bound_bootstrap_and_manifest(self):
        files = self._provision()
        with open(files["bootstrap_path"], "r") as stream:
            bootstrap = stream.read()
        self.assertIn(files["request_path"].replace("\\", "\\\\"), bootstrap)
        self.assertIn(files["ready_path"].replace("\\", "\\\\"), bootstrap)
        self.assertIn('adsbr_relay_ads_start_ticks = "777"', bootstrap)

        with open(files["manifest_path"], "r") as stream:
            manifest = json.load(stream)
        self.assertEqual(32046, manifest["ads_pid"])
        self.assertEqual(777, manifest["ads_start_ticks"])
        self.assertEqual(":1", manifest["display"])
        self.assertEqual("x11-menu-file-queue", manifest["transport"])
        self.assertEqual(files["request_path"], manifest["request_path"])
        self.assertEqual(files["ready_path"], manifest["ready_path"])

        if os.name != "nt":
            manifest_mode = stat.S_IMODE(os.stat(files["manifest_path"]).st_mode)
            identity_dir_mode = stat.S_IMODE(
                os.stat(os.path.dirname(files["bootstrap_path"])).st_mode
            )
            self.assertEqual(0o600, manifest_mode)
            self.assertEqual(0o700, identity_dir_mode)

    def test_explicit_x11_settings_override_process_environment(self):
        xauthority = os.path.join(self.root, "Xauthority")
        with open(xauthority, "w"):
            pass
        files = provision_relay(
            identity=self.identity,
            proc_root=self.proc_root,
            runtime_dir=self.runtime_dir,
            manifest_path=self.manifest_path,
            display=":99",
            xauthority=xauthority,
            menu_x=400,
            menu_y=12,
        )
        with open(files["manifest_path"], "r") as stream:
            manifest = json.load(stream)
        self.assertEqual(":99", manifest["display"])
        self.assertEqual(os.path.realpath(xauthority), manifest["xauthority"])
        self.assertEqual(400, manifest["menu_x"])
        self.assertEqual(12, manifest["menu_y"])

    def test_wait_accepts_only_matching_ready_marker(self):
        files = self._provision()
        with open(files["ready_path"], "w") as stream:
            stream.write(
                "ADS_PID=32046\n"
                "ADS_START_TICKS=777\n"
                "RELAY_READY=PASS\n"
            )
        locator = FakeLocator()
        inspection = wait_for_relay(
            locator, self.identity, files["manifest_path"], 0.1
        )
        self.assertTrue(inspection.ready)
        self.assertGreaterEqual(locator.validations, 1)

    def test_wrong_user_is_rejected_on_linux(self):
        if not hasattr(os, "getuid"):
            self.skipTest("POSIX ownership check")
        self.identity.uid = os.getuid() + 1
        with self.assertRaisesRegex(RuntimeError, "same user"):
            self._provision()

    def test_x11_preflight_reports_missing_commands(self):
        with mock.patch(
            "ads_bridge_lite.relay_install.shutil.which", return_value=None
        ):
            with self.assertRaisesRegex(RuntimeError, "xwininfo,xprop"):
                check_x11_runtime()

    def test_x11_preflight_loads_required_libraries(self):
        with mock.patch(
            "ads_bridge_lite.relay_install.shutil.which",
            return_value="/usr/bin/tool",
        ), mock.patch(
            "ads_bridge_lite.relay_install.ctypes.CDLL"
        ) as loader:
            check_x11_runtime()
        self.assertEqual(
            [mock.call("libX11.so.6"), mock.call("libXtst.so.6")],
            loader.call_args_list,
        )
