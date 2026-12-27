import unittest
import numpy as np

from .clock_witness import adjust,clocks,experiment


class ClockTests(unittest.TestCase):
    def test_constant_bias_and_jump(self):
        t = np.arange(7,dtype=float)
        self.assertAlmostEqual(adjust(-30.,60.,3,t,t+.3),-30.)
        old = t+.3-.5*(t>=3)
        self.assertAlmostEqual(adjust(-30.,60.,3,t,old),0.)
        self.assertAlmostEqual(adjust(-60.,60.,3,t,old),-30.)
        self.assertAlmostEqual(adjust(0.,60.,3,t,old),30.)

    def test_abstention(self):
        t = np.arange(6,dtype=float)
        old = t.copy()
        old[[2,3]] = np.nan
        self.assertAlmostEqual(adjust(30.,60.,3,t,old),30.)
        old[1] = np.nan
        self.assertIsNone(adjust(30.,60.,3,t,old))
        with self.assertRaises(ValueError):
            adjust(30.,60.,3,t,t[:-1])
        with self.assertRaises(ValueError):
            adjust(30.,60.,3,t[::-1],t)

    def test_echo_not_independent(self):
        data = dict(pulse=np.arange(6,dtype=float))
        selected = {i:(i+.1,i+.9) for i in range(6)}
        truth = {i:i for i in selected}
        a = clocks(51,data,selected,truth,3.,0.)
        b = clocks(51,data,selected,truth,3.,.5)
        self.assertEqual(a['echo'],b['echo'])
        for i,pair in selected.items():
            self.assertAlmostEqual(a['independent'][pair]-b['independent'][pair],.5*(i>=3))

    def test_cancellation(self):
        rows = dict(experiment(7500002,.10))
        for case in ('step','shared'):
            for clock in ('original','echo','independent'):
                self.assertEqual(rows[.1,case,0.,clock,'backward'][0],rows[.1,case,.5,clock,'control'][0])
                self.assertEqual(rows[.1,case,0.,clock,'control'][0],rows[.1,case,.5,clock,'forward'][0])
