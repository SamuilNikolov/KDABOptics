import math
import unittest

import numpy as np

from . import clock_gaps as gap
from .freshness import Fix


def fix(t):
    return Fix(t,t+.5,(10.,20.,30.),.6,(30.,0.,0.))


class GapTests(unittest.TestCase):
    def test_expiry(self):
        readings = {(i,i+.5):math.nan for i in range(7)}
        readings[1,1.5] = .6
        readings[6,6.5] = 6.1
        reader = gap.GapCheck('hold',readings)
        x = [reader.prepare(fix(t)).point[0] for t in range(7)]
        np.testing.assert_allclose(x,[10,22,22,22,22,10,7])
        self.assertEqual(fix(1).point[0],10.)

    def test_exclusion(self):
        readings = {(1,1.5):math.nan,(2,2.5):1.5}
        reader = gap.GapCheck('omit',readings)
        self.assertIsNone(reader.prepare(fix(1.)))
        self.assertEqual(reader.prepare(fix(2.)).point,(25.,20.,30.))
        self.assertEqual(reader.prepare(fix(2.)),fix(2.))
        self.assertEqual(gap.GapCheck('raw',readings).prepare(fix(1.)),fix(1.))

    def test_baseline(self):
        stop = lambda:False
        seed = gap.stagger.FIRST_SEED
        old = {k[1]:v for k,v in gap.stagger.trial(seed,1.,stop) if k[-2:]==('gap','raw')}
        outputs = dict(gap.trial(seed,stop))
        self.assertEqual(len(outputs),24)
        for offset,row in old.items():
            np.testing.assert_array_equal(outputs['step',offset,'raw'][:,:5],row)
        with self.assertRaises(InterruptedError):
            next(gap.trial(seed,lambda:True))
