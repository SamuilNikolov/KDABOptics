from copy import deepcopy
from pathlib import Path
import unittest

from .portable_series import compare,ORDER,read

REFERENCE = Path(__file__).resolve().parents[1]/'docs/metrics/guarded_portable_811.json'


class SeriesTests(unittest.TestCase):
    def setUp(self):
        self.reference = read(REFERENCE)
        self.runs = [(deepcopy(self.reference['runs'][k]),dict(
            start=f'2026-12-23T01:0{i}:00+00:00',end=f'2026-12-23T01:0{i}:55+00:00',
            system_cpu_pct=[10,12,39])) for i,k in enumerate(ORDER)]

    def test_counterbalance(self):
        rows = compare(self.runs,self.reference)
        self.assertEqual(len(rows),16)
        self.assertTrue(all(r['median_system_cpu_pct']==12 for r in rows))
        with self.assertRaises(ValueError):
            compare(self.runs[1:],self.reference)

    def test_reject_changed_decision(self):
        self.runs[1][0]['results']['B720']['changed_frames'] += 1
        with self.assertRaisesRegex(ValueError,'different decoded pixels or output'):
            compare(self.runs,self.reference)

    def test_reject_overlap(self):
        self.runs[1][1]['start'] = self.runs[0][1]['start']
        with self.assertRaisesRegex(ValueError,'overlapping'):
            compare(self.runs,self.reference)
