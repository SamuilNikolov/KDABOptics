from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from flight import Fleet
from . import clock_report
from .clock_campaign import measure,protocol,schedule
from .reserve_protocol import write_once
from .check_archive import rows,verify_files
from .check_clock import reconcile


class ClockReportTests(unittest.TestCase):
    def test_pairing_phase_totals_and_readback(self):
        plan = protocol(2)
        fleet = Fleet()
        # Replicate two fixture blocks across all panels for archive mechanics only.
        fixtures = [measure(fleet,dict(actor='DA42',phase='base',seed=i)) for i in (0,1)]
        data = [r for spec in schedule(plan) for r in clock_report.paired(spec,fixtures[spec['seed']])]
        with TemporaryDirectory() as tmp,patch.object(clock_report,'collect',return_value=data):
            root = Path(tmp)
            write_once(root/'plan.json',plan)
            folder = root/'out'
            clock_report.publish(root,folder)
            self.assertEqual(verify_files(folder),2)
            summary,phase = [rows(folder/file) for file in ('summary.csv','phase.csv')]
            self.assertEqual(reconcile(summary,phase,plan),14400)
            for field in ('windows','covers','error_m_n','paired','width_s_n','within_5m'):
                broken = [dict(summary[0],**{field:'999'})]+summary[1:]
                with self.subTest(field=field),self.assertRaises(ValueError):
                    reconcile(broken,phase,plan)
            with self.assertRaises(ValueError):
                reconcile(summary,phase[:-1],plan)
            with self.assertRaises(FileExistsError):
                clock_report.publish(root,folder)
