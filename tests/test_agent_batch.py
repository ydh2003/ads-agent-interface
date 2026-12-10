import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from tests.temp_support import temporary_directory


SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "ads" / "scripts" / "solve_netlist.py"
spec = importlib.util.spec_from_file_location("solve_netlist", str(SCRIPT))
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


class BatchTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("HPEESOF_DIR", None)
        temp = temporary_directory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.install = self.root / "ads"
        bin_dir = self.install / "bin"
        bin_dir.mkdir(parents=True)
        for name in ("hpeesofsimScript", "dsdump"):
            tool = bin_dir / name
            tool.touch()
            tool.chmod(0o700)
        self.run_dir = self.root / "run"
        self.run_dir.mkdir()
        (self.run_dir / "ckt.net").write_text("netlist\n")
        self.dataset = self.run_dir / "ckt.net.ds"

    def solve(self):
        return batch.solve(self.install, self.run_dir, "ckt.net", self.dataset.name)

    def test_success_exports_dataset_with_hashes(self):
        def fake_tool(argv, cwd, stdout, stderr, environment):
            self.assertEqual(environment["HPEESOF_DIR"], str(self.install.resolve()))
            if Path(argv[0]).name == "hpeesofsimScript":
                self.assertEqual(argv[1:], [str(cwd), "ckt.net"])
                self.dataset.write_bytes(b"new dataset")
            else:
                self.assertEqual(argv[1:], [str(self.dataset.resolve())])
                stdout.write_text("test dataset\n")
            return 0

        with patch.object(batch, "invoke", side_effect=fake_tool) as execution:
            evidence = self.solve()
        self.assertEqual(execution.call_count, 2)
        report = json.loads(evidence.read_text())
        self.assertEqual(report["status"], "exported")
        self.assertEqual(report["dataset_sha256"], batch.file_sha256(self.dataset))
        self.assertEqual(report["netlist_sha256"], batch.file_sha256(self.run_dir / "ckt.net"))

    def test_solver_failure_with_partial_dataset_skips_export(self):
        def failed_solve(*args):
            self.dataset.write_bytes(b"partial")
            return 120

        with patch.object(batch, "invoke", side_effect=failed_solve) as execution:
            with self.assertRaisesRegex(RuntimeError, "solver exited with 120"):
                self.solve()
        self.assertEqual(execution.call_count, 1)
        report = json.loads((self.run_dir / ".ads-run" / "status.json").read_text())
        self.assertEqual(report["status"], "failed")
        self.assertNotIn("dataset_sha256", report)

    def test_existing_dataset_blocks_another_run(self):
        self.dataset.write_bytes(b"prior results")
        with patch.object(batch, "invoke") as execution:
            with self.assertRaisesRegex(ValueError, "dataset already exists"):
                self.solve()
        execution.assert_not_called()
        self.assertEqual(self.dataset.read_bytes(), b"prior results")

    def test_existing_run_record_blocks_another_solve(self):
        (self.run_dir / ".ads-run").mkdir()
        with patch.object(batch, "invoke") as execution:
            with self.assertRaises(FileExistsError):
                self.solve()
        execution.assert_not_called()

    def test_path_traversal_is_rejected(self):
        with self.assertRaises(ValueError):
            batch.solve(self.install, self.run_dir, "../outside.net", self.dataset.name)

    def test_wrong_install_in_profile_blocks_solver(self):
        os.environ["HPEESOF_DIR"] = str(self.root / "different-ads")
        with patch.object(batch, "invoke") as execution:
            with self.assertRaisesRegex(ValueError, "load the selected ADS profile"):
                self.solve()
        execution.assert_not_called()
