import unittest

from .block_report import trials,sensitivity
from .check_block import compare


class SummaryTests(unittest.TestCase):
    def test_counts_quantiles_and_ties(self):
        s = next(trials.tasks())
        a = trials.station(trials.Fleet(),s,trials.design())
        refs = {}
        for r in sensitivity([(s,a)]):
            key = r['profile'],r['delay_ms'],r['axis'],r['size']
            if r['method']==trials.REFERENCE:
                refs[key] = r
            compare(r,refs[key],1)
        self.assertEqual(len(refs),656)
        with self.assertRaises(ValueError):
            compare(dict(r,raw_lost=1),refs[key],1)
        with self.assertRaises(ValueError):
            compare(dict(r,block_accurate=2),refs[key],1)
