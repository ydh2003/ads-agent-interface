import contextlib
import io
import json
import os
from types import SimpleNamespace
import unittest
from unittest import mock

from ads_bridge_lite import __version__, cli, updates


class CliTests(unittest.TestCase):
    def test_help_lists_all_public_commands(self):
        parser = cli.build_parser()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as raised:
                parser.parse_args(["--help"])
        self.assertEqual(0, raised.exception.code)
        help_text = output.getvalue()
        for command in (
            "inspect",
            "check-update",
            "run-job",
            "sim-snapshot",
            "wait-simulation",
            "dump-dataset",
            "wait-simulator-exit",
        ):
            self.assertIn(command, help_text)

    def test_reports_installed_version(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as raised:
                cli.main(["--version"])
        self.assertEqual(0, raised.exception.code)
        self.assertEqual("ads-bridge-lite " + __version__, output.getvalue().strip())

    def test_reports_explicit_update_check_as_json(self):
        output = io.StringIO()
        record = {"status": "update-available", "current_version": __version__, "latest_tag": "v99.0.0"}
        with mock.patch.object(updates, "check_update", return_value=record) as check:
            with contextlib.redirect_stdout(output):
                with self.assertRaises(SystemExit) as raised:
                    cli.main(["check-update", "--json"])
        self.assertEqual(0, raised.exception.code)
        self.assertEqual(record, json.loads(output.getvalue()))
        check.assert_called_once_with(refresh=True)

    def test_version_notice_preserves_job_output_and_exit_status(self):
        output = io.StringIO()
        errors = io.StringIO()
        record = {"status": "update-available", "current_version": __version__, "latest_tag": "v99.0.0"}

        def fail_job(args):
            print("JOB_STATUS=ERROR")
            return 10

        with mock.patch.dict(os.environ, {updates.UPDATE_CHECK_ENV: "1"}):
            with mock.patch.object(cli, "command_run_job", side_effect=fail_job):
                with mock.patch.object(updates, "check_update", return_value=record):
                    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                        with self.assertRaises(SystemExit) as raised:
                            cli.main(["run-job", "--job", "job.ael", "--job-sha256", "unused", "--nonce", "test"])
        self.assertEqual(10, raised.exception.code)
        self.assertEqual("JOB_STATUS=ERROR\n", output.getvalue())
        self.assertTrue(errors.getvalue().startswith(updates.NOTICE_PREFIX))
        self.assertEqual(record, json.loads(errors.getvalue()[len(updates.NOTICE_PREFIX):]))

    def test_auto_check_can_be_disabled(self):
        with mock.patch.dict(os.environ, {updates.UPDATE_CHECK_ENV: "0"}):
            with mock.patch.object(updates, "check_update") as check:
                updates.notify_on_use()
        check.assert_not_called()

    def test_relay_can_fall_back_to_x11_before_dispatch(self):
        endpoint = SimpleNamespace(ads_pid=32046)
        args = SimpleNamespace(relay_trigger="auto", relay_timeout=2, proc_root="/proc")
        with mock.patch.object(cli, "read_process_environment", return_value={}):
            with mock.patch.object(cli, "prepare_atspi_trigger", side_effect=cli.AtspiUnavailable("not registered")):
                with mock.patch.object(cli, "check_x11_runtime") as x11:
                    transport = cli._relay_transport(endpoint, args)
        self.assertEqual("x11", transport.trigger_name)
        x11.assert_called_once_with()

    def test_explicit_atspi_reports_unavailable_before_x11(self):
        endpoint = SimpleNamespace(ads_pid=32046)
        args = SimpleNamespace(relay_trigger="atspi", relay_timeout=2, proc_root="/proc")
        with mock.patch.object(cli, "read_process_environment", return_value={}):
            with mock.patch.object(cli, "prepare_atspi_trigger", side_effect=cli.AtspiUnavailable("not registered")):
                with mock.patch.object(cli, "check_x11_runtime") as x11:
                    with self.assertRaisesRegex(cli.AtspiUnavailable, "not registered"):
                        cli._relay_transport(endpoint, args)
        x11.assert_not_called()
