import unittest
import numpy as np

from .refit_stats import calibration,report,NAMES,METHODS


class RefitStatsTests(unittest.TestCase):
    def test_keep_misses_and_split_calibration(self):
        groups = {}
        for part in ('calibration','transfer'):
            for m in METHODS:
                a = np.ones((6,len(NAMES)))
                a[:,NAMES.index('early')] = 0
                a[0,NAMES.index('raw')] = 0
                a[1,NAMES.index('quiet')] = 0
                a[2,NAMES.index('aligned')] = 0
                a[3,NAMES.index('time')] = 3.
                a[4,NAMES.index('error')] = 6. if m=='original' else 2.
                a[2,NAMES.index('time_error')] = 7. if part=='transfer' else 2.
                groups['circuit',part,'quick',0,'lateral',25,m] = a
        scales = calibration(groups)
        self.assertEqual(scales['linked'],dict(count=4,covered=4,multiplier=2.))
        r = next(r for r in report(groups,scales) if r['part']=='transfer' and r['method']=='linked')
        self.assertEqual((r['raw'],r['measured'],r['signed'],r['prompt'],r['accurate']),(5,4,3,2,2))
        self.assertEqual((r['covered'],r['gained'],r['lost']),(3,1,0))
