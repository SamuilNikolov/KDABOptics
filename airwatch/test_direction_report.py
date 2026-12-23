import unittest

from .check_direction import check_pair
from .direction_report import aggregate,pair


class DirectionReportTests(unittest.TestCase):
    def test_match_control_to_direction_and_scale(self):
        rows = []
        for o in ('same','opposite'):
            for c in ('nominal','speed10'):
                for k in ('reported','span'):
                    hit = c=='speed10' and (o=='opposite' or k=='span')
                    control = c=='nominal' and o=='opposite' and k=='span'
                    rows.append(dict(case=c,position='radial150',scale=k,orientation=o,
                                     first_s=.8 if hit or control else None,
                                     verified_s=.8 if hit or control else None,
                                     settled_s=1. if hit or control else None,settled_votes=34,
                                     early=False,verified=40,votes=38,error_p50=.6))
        spec = dict(clip='WX_Heavy_departure_DA42',seed=0)
        results = {(r['orientation'],r['scale']):aggregate([r])
                   for r in pair(spec,rows) if r['case']=='speed10'}
        a = results['same','span']
        self.assertEqual(a['report_gained'],1)
        check_pair(a,results['same','reported'],'report')
        b = results['opposite','span']
        self.assertEqual(b['confirmed'],1)
        self.assertEqual(b['paired'],0)
        self.assertEqual(b['same_common'],0)
        check_pair(b,a,'same')
        with self.assertRaises(ValueError):
            check_pair(dict(b,same_lost=1),a,'same')
        self.assertEqual(results['opposite','reported']['same_gained'],1)
