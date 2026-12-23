import unittest

from .check_memory import gain
from .dose_trial import GRID
from .memory_report import summaries
from .memory_scale import METHODS


class MemoryReportTests(unittest.TestCase):
    def test_gain_uses_matched_control(self):
        def sample(j):
            def outcome(m):
                detected = [d>=25 and k not in ('control','radial') for k,d in GRID]
                detected[0] = m=='direct' and j==0
                if m=='peak' and j in (1,2):
                    detected = [False]*len(GRID)
                return dict(early=False,first_s=[1. if a else -1. for a in detected],
                            aligned=detected,covered=[True]*len(GRID),
                            first_error=[2.]*len(GRID),late_lower=[0.]*len(GRID))
            return dict(methods={k:outcome(k) for k in METHODS},
                        late_truth=[0.]*len(GRID),late_error=[0.]*len(GRID))
        group = [sample(i) for i in range(4)]
        stats = {}
        for rows,_ in summaries(group,'matched',0):
            a = rows[GRID.index(('lateral',25))]
            stats[a['method']] = a
        d = stats['direct']
        self.assertEqual((d['signed'],d['gained'],d['lost']),(3,2,1))
        gain(d,stats['peak'],2,1)
        for a,b in [(1,1),(3,2),(-1,0)]:
            with self.assertRaises(ValueError):
                gain(d,stats['peak'],a,b)
