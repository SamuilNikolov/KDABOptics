import unittest

from .check_height import counts
from .height_report import pair,aggregate


class HeightReportTests(unittest.TestCase):
    def test_only_use_matching_controls(self):
        cases = [('quiet',0),('east_drift',1),('up_east_drift',1),('up10',1)]
        rows = [dict(case=c,duration=6,sigma=3.,arm='selected',mode='horizontal',valid=True,
                     expected_m=10. if c.startswith('up') else 0.,vector=None if 'drift' in c else False,
                     sign=s,status='bounded',low_m=8.*s-1.,high_m=13.*s+1.,estimate_m=10.*s)
                for c,s in cases]
        panel = list(pair(dict(seed=0),rows))
        self.assertFalse(panel[2]['quiet'])
        self.assertTrue(panel[3]['quiet'])
        self.assertEqual(aggregate([panel[2]])['paired'],0)
        r = dict(aggregate([panel[3]]*40),case='up10',arm='selected',scope='base')
        self.assertEqual(counts(r)['paired_without_vector'],40)
        with self.assertRaises(ValueError):
            counts(dict(r,valid=39))
        with self.assertRaises(ValueError):
            counts(dict(r,hit_error_m_n=39))
        with self.assertRaises(ValueError):
            counts(dict(r,covered=41))

    def test_no_target_for_changing_radial_error(self):
        row = dict(case='radial150',status='bounded',mode='constant',valid=True,sign=1,low_m=5.,
                   high_m=10.,estimate_m=8.,vector=False,expected_m=None,quiet=None)
        r = dict(aggregate([row]*40),case=row['case'],arm='constant',scope='base')
        self.assertEqual(counts(r)['alerts'],40)
        self.assertEqual(r['error_m_n'],0)
        self.assertIsNone(r['error_m_p50'])
