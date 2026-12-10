import os
import unittest

from ads_bridge_lite.session import ProcfsAdsLocator, SessionChanged

from proc_fixture import create_ads_process
from temp_support import temporary_directory


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = temporary_directory()
        self.root = self.temporary_directory.name
        self.proc_root = os.path.join(self.root, "proc")
        self.assets = os.path.join(self.root, "assets")
        self.fixture = create_ads_process(self.proc_root, self.assets)
        self.locator = ProcfsAdsLocator(
            ads_user="test-user", uid=1000, proc_root=self.proc_root
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_discovers_complete_identity(self):
        identity = self.locator.locate()
        self.assertEqual(32046, identity.pid)
        self.assertEqual(777, identity.start_ticks)
        self.assertEqual(41782, identity.portmapper)
        self.assertEqual(os.path.realpath(self.fixture["workspace"]), identity.cwd)
        self.assertEqual(os.path.realpath(self.fixture["library"]), identity.library)
        self.assertEqual(
            (
                os.path.realpath(self.fixture["loader_a"]),
                os.path.realpath(self.fixture["loader_b"]),
            ),
            identity.loader_components,
        )

    def test_detects_identity_change(self):
        identity = self.locator.locate()
        stat_path = os.path.join(self.fixture["process_dir"], "stat")
        suffix = ["S"] + ["0"] * 18 + ["778"]
        with open(stat_path, "w") as stream:
            stream.write("32046 (hpeesofde) {0}\n".format(" ".join(suffix)))
        with self.assertRaises(SessionChanged):
            self.locator.validate(identity)
