import contextlib
import io
import unittest

from ads_bridge_lite.cli import build_parser


class CliTests(unittest.TestCase):
    def test_help_lists_all_public_commands(self):
        parser = build_parser()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as raised:
                parser.parse_args(["--help"])
        self.assertEqual(0, raised.exception.code)
        help_text = output.getvalue()
        for command in (
            "inspect",
            "run-job",
            "sim-snapshot",
            "wait-simulation",
            "dump-dataset",
            "wait-simulator-exit",
        ):
            self.assertIn(command, help_text)
