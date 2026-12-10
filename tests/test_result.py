import os
import unittest

from ads_bridge_lite.result import ResultError, parse_result, wait_for_result

from temp_support import temporary_directory


class ResultTests(unittest.TestCase):
    def test_accepts_success_and_preserves_raw_fields(self):
        raw = (
            "NONCE=job-001\n"
            "STATUS=OK\n"
            "PHASE=netlist\n"
            "RESULT=VALUE=42\n"
            "END=job-001\n"
        )
        result = parse_result(raw, "job-001")
        self.assertTrue(result.ok)
        self.assertEqual(raw, result.raw)
        self.assertEqual(["VALUE=42"], result.fields["RESULT"])

    def test_accepts_structured_error_without_interpreting_it(self):
        raw = (
            "NONCE=job-err\n"
            "STATUS=ERROR\n"
            "ERROR_CODE=344\n"
            "ERROR_CLASS=\"AEL\"\n"
            "SOURCE_LINE=38\n"
            "END=job-err\n"
        )
        result = parse_result(raw, "job-err")
        self.assertFalse(result.ok)
        self.assertEqual(["344"], result.fields["ERROR_CODE"])

    def test_rejects_done_without_matching_end(self):
        with self.assertRaises(ResultError):
            parse_result(
                "NONCE=job-001\nSTATUS=STARTED\n",
                "job-001",
            )

    def test_wait_rejects_stale_nonce(self):
        with temporary_directory() as root:
            path = os.path.join(root, "result.txt")
            with open(path, "w") as stream:
                stream.write("NONCE=old\nSTATUS=OK\nEND=old\n")
            with self.assertRaises(ResultError):
                wait_for_result(path, "new", 0.01)
