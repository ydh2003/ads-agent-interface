import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import Mock, patch
from ads_bridge_lite import cli, job, result, simulation, session
from ads_bridge_lite.backends import relay
from proc_fixture import create_ads_process
from simulation_fixture import write_simulator

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills'/'ads'/'scripts'))
import design
import legacy_design
import solve_netlist as batch


class Guards(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name).resolve()

    def test_mixed_receipts(self):
        for raw in ['NONCE=old\nSTATUS=OK\nEND=old\nNONCE=n\nEND=n',
                    'END=n\nNONCE=n\nSTATUS=OK','NONCE=n\nSTATUS=OK\nEND=n\ntail=1',
                    'NONCE=n\nSTATUS=OK\nNOT_VALID=1\nEND=n']:
            with self.assertRaises(result.ResultError):
                result.parse_result(raw,'n','VALID=1' if 'NOT_VALID' in raw else None)

    def test_library_escape_and_explicit_opt_in(self):
        root=self.root/'copy'
        root.mkdir()
        lib=Obj(path=self.root,is_writable=True)
        with self.assertRaises(ValueError):
            design.guard_library(lib,root)
        self.assertEqual(design.guard_library(lib,root,self.root),self.root)
        (root/'lib.defs').write_text('DEFINE lib ..\n')
        with self.assertRaises(ValueError):
            legacy_design.confirm_local_library(root,'lib',self.root)
        (root/'lib').mkdir()
        (root/'lib.defs').write_text('DEFINE lib lib\n')
        legacy_design.confirm_local_library(root,'lib',root/'lib')

    def test_no_partial_transaction(self):
        db=Mock()
        cell=Mock()
        cell.get_instance.return_value.parameters={'R':Obj(value='50')}
        edits=[dict(instance=name,parameter='R',expect=old,value='75') for name,old in [('R1','50'),('R2','10')]]
        with self.assertRaises(ValueError):
            design.apply_changes(db,cell,edits)
        db.Transaction.assert_not_called()
        cell.save_design.assert_not_called()

    def test_different_old_output(self):
        stale=self.root/'old.DS'
        stale.write_bytes(b'saved')
        with self.assertRaises(ValueError):
            batch.inputs(self.root)
        self.assertEqual(stale.read_bytes(),b'saved')

    def test_staging_is_exclusive(self):
        (self.root/'c.net').write_text('input')
        stage=self.root/'run'
        batch.stage(self.root,stage,['c.net'])
        with self.assertRaises(FileExistsError):
            batch.stage(self.root,stage,['c.net'])

    def test_no_network_on_inspect(self):
        with patch.dict(os.environ), patch.object(cli,'command_inspect',return_value=0), patch.object(cli.updates,'notify_on_use') as call:
            os.environ.pop(cli.updates.UPDATE_CHECK_ENV, None)
            with self.assertRaises(SystemExit) as rc:
                cli.main(['inspect'])
            self.assertEqual(rc.exception.code,0)
            call.assert_not_called()

    def test_preexisting_popup(self):
        with patch.object(relay,'_window_ids',side_effect=[[],[10],[20]]), patch.object(relay,'_x11_click') as click:
            with self.assertRaises(relay.RelayError):
                relay._trigger_x11_menu(None,1)
            click.assert_not_called()

    def test_relay_does_not_require_gemx(self):
        proc=self.root/'proc'
        data=create_ads_process(str(proc),str(self.root/'assets'))
        (Path(data['process_dir'])/'maps').unlink()
        locator=session.ProcfsAdsLocator('test',1000,str(proc),require_portmapper=False)
        self.assertIsNone(locator.locate().library)

    def test_late_second_process_and_stale_log(self):
        proc=self.root/'proc'
        write_simulator(str(proc),str(self.root),123)
        loc=simulation.ProcfsSimulatorLocator('test',1000,str(proc))
        log=self.root/'job.log'
        log.write_text('done\n')
        cursor=simulation.log_cursor(str(log))
        with log.open('a') as stream:
            stream.write('new task\n')
        self.assertFalse(simulation._markers(str(log),['done'],time.time()-10,cursor))
        ds=self.root/'new.ds'
        ds.write_bytes(b'bytes')
        first=loc.snapshot()
        write_simulator(str(proc),str(self.root),456)
        with patch.object(loc,'snapshot',side_effect=[first,loc.snapshot()]):
            with self.assertRaisesRegex(simulation.SimulationError,'multiple'):
                simulation.wait_for_simulation(loc,(),str(ds),time.time()-2,1,str(log),['done'],.01,.5)
        with patch.object(loc,'_read_identity',side_effect=PermissionError()):
            with self.assertRaises(simulation.SimulationError):
                loc.exact_alive(first[123])

    def test_missing_receipt_archives_unknown(self):
        path=self.root/'job.ael'
        path.write_text('inert')
        loc=Mock()
        with patch.dict(os.environ,ADS_BRIDGE_LITE_ENABLE='1'):
            with self.assertRaises(result.ResultError):
                job.execute_job(Obj(),loc,str(path),session.sha256_file(path),str(self.root),str(self.root/'result.txt'),'id',.01,transport_factory=Mock())
        self.assertEqual(loc.validate.call_count,2)
        self.assertIn('dispatched_unknown',(self.root/'receipts'/'id.json').read_text())
