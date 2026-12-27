import unittest
from pathlib import Path

from .coherence_losses import partition,study


class LossTests(unittest.TestCase):
    def test_disjoint(self):
        sample = dict(released=17,abstained=70,absent=13,retained=13,paired=11,within5=4)
        self.assertEqual(list(partition(sample,100).values()),[13,70,4,2,7,4])
        with self.assertRaises(ValueError):
            partition(dict(sample,retained=10),100)

    def test_exports(self):
        rows = list(study(Path(__file__).resolve().parents[1]/'docs/metrics/pulse'))
        self.assertEqual(len(rows),640)
        result, = [row for row in rows if row['case']=='shared' and row['method']=='fusion'
                   and row['arm']=='forward' and row['group']=='all']
        self.assertEqual((result['total'],result['absent'],result['screened']),(9000,7050,886))
