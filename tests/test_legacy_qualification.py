import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ads/scripts"))
import legacy_design
import legacy_sp


def text():
    cols = ("S[1,1]", "S[2,1]", "S[1,2]", "S[2,2]", "PortZ[1]", "PortZ[2]")
    s = '* Vectorset name: "SP1.SP"\n0: "freq" 0 r\n'
    for i, col in enumerate(cols):
        s += '{}: "{}" 0 c\n'.format(i, col)
    s += '* Leaf node name: "single"\n* Number of points: 3\n'
    for i, f in enumerate((1e9, 1.5e9, 2e9)):
        s += "{}: {}\n".format(i, f)
        for v in (1 / 3, 2 / 3, 2 / 3, 1 / 3, 50, 50):
            s += "({}, 0)\n".format(v)
    return s


class Qualification(unittest.TestCase):
    def test_series_full_complex_check(self):
        self.assertEqual(legacy_sp.check_dump(text(), "series", 50)["max_abs"], 0)
        for bad in (
            text() + text(),
            text()[:-12],
            text().replace("50, 0", "75, 0"),
            text().replace("1: 1500", "1: 1600"),
            text().replace(", 0)", ", nan)"),
            text().replace(", 0)", ", 0.001)", 1),
        ):
            with self.assertRaises(ValueError):
                legacy_sp.check_dump(bad, "series", 50)

    def test_hidden_writepath(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root / "lib").mkdir()
            defs = root / "lib.defs"
            for dest in ("..", "lib\nASSIGN lib writePath lib"):
                defs.write_text("DEFINE lib lib\nASSIGN lib writePath " + dest + "\n")
                with self.assertRaisesRegex(ValueError, "writePath"):
                    legacy_design.confirm_local_library(root, "lib", root / "lib")
            defs.write_text("DEFINE lib lib\nASSIGN lib writePath lib\n")
            self.assertEqual(legacy_design.confirm_local_library(root, "lib", root / "lib"), root / "lib")
