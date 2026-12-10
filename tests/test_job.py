import hashlib
import os
import unittest

from ads_bridge_lite.backends.gemx_ads2020 import build_load_command
from ads_bridge_lite.job import JobError, execute_job, validate_job_file

from temp_support import temporary_directory


class FakeIdentity(object):
    pass


class FakeLocator(object):
    def __init__(self):
        self.calls = 0

    def validate(self, identity):
        self.calls += 1
        return identity


class FakeTransportResult(object):
    send_result = 1
    terminal_type = 8

    def __init__(self, payload):
        self.terminal_payload = payload


class JobTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = temporary_directory()
        self.root = self.temporary_directory.name
        self.runtime = os.path.join(self.root, "runtime")
        os.makedirs(self.runtime)
        self.job = os.path.join(self.runtime, "job-001.ael")
        with open(self.job, "wb") as stream:
            stream.write(b"decl value = 42;\n")
        self.digest = hashlib.sha256(b"decl value = 42;\n").hexdigest()
        self.result_file = os.path.join(self.runtime, "result.txt")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_requires_matching_job_hash(self):
        with self.assertRaises(JobError):
            validate_job_file(self.job, self.runtime, "0" * 64)

    def test_rejects_job_outside_runtime(self):
        outside = os.path.join(self.root, "outside.ael")
        with open(outside, "wb") as stream:
            stream.write(b"outside")
        digest = hashlib.sha256(b"outside").hexdigest()
        with self.assertRaises(JobError):
            validate_job_file(outside, self.runtime, digest)

    def test_executes_one_load_and_returns_raw_result(self):
        old_enable = os.environ.get("ADS_BRIDGE_LITE_ENABLE")
        os.environ["ADS_BRIDGE_LITE_ENABLE"] = "1"
        locator = FakeLocator()

        result_file = self.result_file

        class Factory(object):
            def __init__(self, identity):
                self.identity = identity

            def send(self, command):
                with open(result_file, "w") as stream:
                    stream.write(
                        "NONCE=job-001\n"
                        "STATUS=OK\n"
                        "VALUE=42\n"
                        "END=job-001\n"
                    )
                return FakeTransportResult(command)

        try:
            actual, command, transport, result = execute_job(
                identity=FakeIdentity(),
                locator=locator,
                job_path=self.job,
                job_sha256=self.digest,
                runtime_dir=self.runtime,
                result_file=self.result_file,
                nonce="job-001",
                transport_factory=Factory,
            )
        finally:
            if old_enable is None:
                os.environ.pop("ADS_BRIDGE_LITE_ENABLE", None)
            else:
                os.environ["ADS_BRIDGE_LITE_ENABLE"] = old_enable

        self.assertEqual(self.digest, actual)
        self.assertEqual(build_load_command(os.path.realpath(self.job)), command)
        self.assertEqual(command, transport.terminal_payload)
        self.assertTrue(result.ok)
        self.assertEqual(2, locator.calls)
