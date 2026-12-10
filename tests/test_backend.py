import unittest

from ads_bridge_lite.backends.gemx_ads2020 import build_load_command


class BackendTests(unittest.TestCase):
    def test_load_command_quotes_path(self):
        self.assertEqual(
            'AEL load("/tmp/a\\\"b.ael");',
            build_load_command('/tmp/a"b.ael'),
        )
