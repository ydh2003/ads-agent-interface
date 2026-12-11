import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from ads_bridge_lite.backends import relay
from ads_bridge_lite.backends.gemx_ads2020 import build_load_command
from ads_bridge_lite.backends.relay import RelayError, ResidentRelayTransport, inspect_relay
from ads_bridge_lite.session import ProcfsAdsLocator, SessionError

from proc_fixture import create_ads_process
from temp_support import temporary_directory


class RelayTests(unittest.TestCase):
    def setUp(self):
        directory = temporary_directory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.identity = SimpleNamespace(pid=32046, start_ticks=777,
                                        uid=os.getuid() if hasattr(os, "getuid") else 0)
        self.manifest = self.root / "relay.json"
        self.request = self.root / "request.ready"
        self.ready = self.root / "relay.ready"
        self.job = self.root / "example job.ael"
        self.job.write_text("evaluate(\"6*7\");", encoding="ascii")
        self.manifest.write_text(json.dumps({
            "protocol": "ads-bridge-relay-v1", "transport": "x11-menu-file-queue",
            "ads_pid": 32046, "ads_start_ticks": 777, "display": ":91",
            "ready_path": str(self.ready), "request_path": str(self.request),
        }), encoding="ascii")
        self.manifest.chmod(0o600)
        self.ready.write_text("ADS_PID=32046\nADS_START_TICKS=777\nRELAY_READY=PASS\n", encoding="ascii")

    def transport(self, trigger):
        check = inspect_relay(str(self.manifest), self.identity)
        self.assertTrue(check.ready, check.reason)
        return ResidentRelayTransport(check.endpoint, 0.1, trigger=trigger)

    def test_ready_marker_must_belong_to_selected_process(self):
        self.identity.start_ticks = 408
        self.assertFalse(inspect_relay(str(self.manifest), self.identity).ready)

    def test_delivers_complete_job_to_selected_endpoint(self):
        def consume(endpoint, timeout):
            self.assertEqual(32046, endpoint.ads_pid)
            self.assertEqual(str(self.job), self.request.read_text(encoding="ascii"))
            self.request.unlink()

        result = self.transport(consume).send(build_load_command(str(self.job)))
        self.assertEqual("result-file", result.wait_mode)
        self.assertFalse(self.request.exists())

    def test_failed_dispatch_does_not_leave_job_in_queue(self):
        def fail(endpoint, timeout):
            raise RelayError("test click failed")

        with self.assertRaisesRegex(RelayError, "test click failed"):
            self.transport(fail).send(build_load_command(str(self.job)))
        self.assertFalse(self.request.exists())

    def test_existing_queue_is_left_intact(self):
        self.request.write_text("other job", encoding="ascii")
        with self.assertRaisesRegex(RelayError, "pending request"):
            self.transport(self.fail).send(build_load_command(str(self.job)))
        self.assertEqual("other job", self.request.read_text(encoding="ascii"))

    def test_selects_emx_pipe_pid_without_weakening_direct_mode(self):
        proc = self.root / "proc"
        arrays = create_ads_process(str(proc), str(self.root / "assets"), uid=1000)
        cmdline = Path(arrays["process_dir"]) / "cmdline"
        cmdline.write_bytes(b"hpeesofde\0-emx_emxin\x006\0-emx_emxout\x009\0")
        relay = ProcfsAdsLocator(uid=1000, ads_user="fixture", proc_root=str(proc),
                                 target_pid=32046, require_portmapper=False)
        self.assertIsNone(relay.locate().portmapper)
        direct = ProcfsAdsLocator(uid=1000, ads_user="fixture", proc_root=str(proc))
        with self.assertRaisesRegex(SessionError, "no -portmapper"):
            direct.locate()


class RelayMenuTests(unittest.TestCase):
    def setUp(self):
        self.endpoint = SimpleNamespace(menu_x=375, menu_y=10)
        self.x11 = mock.Mock()
        self.x11.windows.side_effect = [[], [10], [], [20]]
        patcher = mock.patch.multiple(
            relay,
            _window_ids=self.x11.windows,
            _active_x11_window=self.x11.active,
            _request_x11_activation=self.x11.activate,
            _x11_click=self.x11.click,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_activates_main_before_clicking_and_restores_schematic(self):
        self.x11.active.side_effect = [30, 30, 10, 10]

        relay._trigger_x11_menu(self.endpoint, 1)

        calls = [call for call in self.x11.mock_calls if call[0] != "windows"]
        self.assertEqual([
            mock.call.active(self.endpoint),
            mock.call.activate(self.endpoint, 10, 30),
            mock.call.active(self.endpoint),
            mock.call.active(self.endpoint),
            mock.call.click(self.endpoint, 10, 375, 10),
            mock.call.click(self.endpoint, 20, None, None, direct_event=True),
            mock.call.active(self.endpoint),
            mock.call.activate(self.endpoint, 30, 10),
        ], calls)

    def test_activation_timeout_leaves_the_pointer_alone(self):
        self.x11.active.return_value = 30

        with self.assertRaisesRegex(RelayError, "did not activate ADS Main"):
            relay._trigger_x11_menu(self.endpoint, 0)

        self.x11.activate.assert_called_once_with(self.endpoint, 10, 30)
        self.x11.click.assert_not_called()

    def test_preserves_focus_if_it_has_already_left_main(self):
        self.x11.active.side_effect = [30, 10, 40]

        relay._trigger_x11_menu(self.endpoint, 1)

        self.x11.activate.assert_called_once_with(self.endpoint, 10, 30)

    def test_uses_the_existing_clicks_on_a_display_without_ewmh(self):
        self.x11.active.return_value = None

        relay._trigger_x11_menu(self.endpoint, 1)

        self.x11.activate.assert_not_called()
        self.assertEqual([
            mock.call(self.endpoint, 10, 375, 10),
            mock.call(self.endpoint, 20, None, None, direct_event=True),
        ], self.x11.click.call_args_list)
