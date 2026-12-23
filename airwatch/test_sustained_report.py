import unittest

from .check_sustained import cell
from .sustained_report import GRID,POLICIES,summarize


class FollowTests(unittest.TestCase):
    def test_compare_same_surviving_detections(self):
        j = GRID.index(('lateral',25))
        def station(delay,initial,after):
            n = len(GRID)
            def values(value):
                x = [-1.]*n
                x[j] = value
                return x
            flags = [False]*n
            flags[j] = True
            r = dict(early=False,first_s=values(delay),first_estimate=values(12.),
                     actual=values(25.),aligned=flags,peak_supported=flags,first_error=values(1.),
                     instant_error=values(initial),follow_error=values(after),
                     follow_s=values(delay+2.2 if after>=0. else -1.),
                     follow_estimate=values(24. if after>=0. else -1.),still_active=[False]*n)
            return dict.fromkeys(POLICIES,r)
        data = [station(1.,13.,1.),station(8.,40.,-1.)]
        rows = list(summarize(data,'matched',0))
        row = rows[j]
        self.assertEqual((row['signed'],row['followed'],row['still_active']),(2,1,0))
        self.assertEqual(row['instant_error_p50'],26.5)
        self.assertEqual(row['initial_matched_p50'],13.)
        self.assertEqual((row['follow_5m'],row['improved']),(1,1))
        cell(row,2)
        with self.assertRaises(ValueError):
            cell(dict(row,followed=0),2)
