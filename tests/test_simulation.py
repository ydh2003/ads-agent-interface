import os
import sys
import time
import unittest

from ads_bridge_lite.simulation import (
    ProcfsSimulatorLocator,
    SimulationError,
    baseline_keys,
    dump_dataset,
    parse_identity_token,
    wait_for_simulation,
    wait_for_simulator_exit,
)

from simulation_fixture import write_simulator
from temp_support import temporary_directory


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = temporary_directory()
        self.root = self.temporary_directory.name
        self.proc_root = os.path.join(self.root, "proc")
        self.workspace = os.path.join(self.root, "assets", "workspace")
        self.output = os.path.join(self.root, "output")
        os.makedirs(self.output)
        self.primary_dir = write_simulator(
            self.proc_root, self.workspace, 62947, ticks=845393605
        )
        second_comm = os.path.join(self.proc_root, "62948", "comm")
        os.makedirs(os.path.dirname(second_comm))
        with open(second_comm, "w") as stream:
            stream.write("inactive\n")
        self.locator = ProcfsSimulatorLocator(
            ads_user="test-user", uid=1000, proc_root=self.proc_root
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_snapshot_returns_exact_identity_token(self):
        snapshot = self.locator.snapshot()
        self.assertEqual([62947], sorted(snapshot))
        self.assertEqual("62947:845393605", snapshot[62947].token)

    def test_identity_token_parser(self):
        self.assertEqual((62947, 845393605), parse_identity_token("62947:845393605"))
        self.assertEqual(
            frozenset(((62947, 845393605),)),
            baseline_keys(["62947:845393605"]),
        )

    def test_wait_requires_one_new_simulator_and_fresh_dataset(self):
        dataset = os.path.join(self.output, "fresh.ds")
        log_path = os.path.join(self.output, "simulation.log")
        with open(dataset, "wb") as stream:
            stream.write(b"dataset-bytes")
        with open(log_path, "w") as stream:
            stream.write("DC convergence achieved in 28 iterations.\n")

        evidence = wait_for_simulation(
            locator=self.locator,
            baseline=frozenset(),
            dataset=dataset,
            started_after=time.time() - 5.0,
            timeout_seconds=0.2,
            log_path=log_path,
            required_log_markers=("DC convergence achieved",),
            settle_seconds=0.0,
        )
        self.assertEqual(62947, evidence.simulator.pid)
        self.assertEqual(os.path.realpath(dataset), evidence.dataset)
        self.assertTrue(evidence.dataset_sha256)

    def test_rejects_multiple_new_simulators(self):
        write_simulator(self.proc_root, self.workspace, 62948, ticks=999)
        dataset = os.path.join(self.output, "multiple.ds")
        with open(dataset, "wb") as stream:
            stream.write(b"dataset")
        with self.assertRaises(SimulationError):
            wait_for_simulation(
                locator=self.locator,
                baseline=frozenset(),
                dataset=dataset,
                started_after=time.time() - 5.0,
                timeout_seconds=0.2,
                settle_seconds=0.0,
            )

    def test_wait_for_exact_exit(self):
        identity = self.locator.snapshot()[62947]
        with open(os.path.join(self.primary_dir, "comm"), "w") as stream:
            stream.write("released\n")
        self.assertTrue(
            wait_for_simulator_exit(
                self.locator, identity, timeout_seconds=0.1
            )
        )

    def test_dsdump_rejects_relative_paths(self):
        with self.assertRaises(SimulationError):
            dump_dataset("relative.ds")

    def test_dsdump_returns_child_output(self):
        program = os.path.join(self.output, "fake_dsdump_program.py")
        with open(program, "w") as stream:
            stream.write("print('VECTOR=42')\n")
        result = dump_dataset(
            dataset=program,
            executable=sys.executable,
            timeout_seconds=2.0,
        )
        self.assertEqual(0, result.returncode)
        self.assertIn("VECTOR=42", result.stdout)
