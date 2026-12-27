import time
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from . import clock_yield as study


class YieldTests(unittest.TestCase):
    def test_aggregation(self):
        record = np.zeros((3,8))
        record[:,7] = [2.,4.,6.]
        record[1:,3:5] = 1.
        def fake(seed,stop):
            yield ('shared','none',0.,'hold'),record
            delayed = record.copy()
            delayed[:,7] += 2.
            yield ('shared','none',3.5,'linear'),delayed
        with patch.object(study.wait,'trial',fake):
            rows = list(study.study(Path('.'),18,time.time()+1))
        self.assertEqual(len(rows),24)
        row, = [x for x in rows if x['method']=='linear' and x['arm']=='forward'
                and x['cutoff_s']==5.]
        self.assertEqual((row['timely'],row['after_cut'],row['lost']),(0,18,18))

    def test_deadline(self):
        a = np.zeros((3,8))
        a[:,7] = [-.1,5.,5.1]
        a[:,2] = 1
        a[1:,3:5] = 1
        row = study.outcomes(a,5.)
        np.testing.assert_array_equal(row[:,0],[1,1,0])
        np.testing.assert_array_equal(row[:,1],[0,1,0])
        np.testing.assert_array_equal(row[:,2],[0,0,1])
        np.testing.assert_array_equal(study.outcomes(a,None)[:,0],[1,1,1])

    def test_do_not_reclassify_unpaired(self):
        a = np.zeros((3,8))
        a[:,7] = [6.,3.,4.]
        a[:,2] = 1
        row = study.outcomes(a,5.)
        self.assertFalse(row[:,0].any())
        self.assertTrue(row[0,2])
        with self.assertRaises(InterruptedError):
            next(study.study(Path('.'),18,time.time()-1.))
