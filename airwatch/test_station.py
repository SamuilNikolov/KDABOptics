import unittest

import numpy as np

from .phase_trials import CASES,conditions
from .freshness_trials import draw
from .station_gap import measure
from .station_trials import clock,observe,background,layout,COUNTS


class StationTests(unittest.TestCase):
    def test_shift_invariant_and_causal(self):
        times = np.arange(80)*.1
        times[40:] += .5
        data = np.column_stack((times+.01,times))
        a = measure(data,7.4)
        self.assertAlmostEqual(a.left,3.9)
        self.assertAlmostEqual(a.right,4.5)
        self.assertTrue(a.closed)
        self.assertEqual(a,measure(np.vstack((data,[7.6,4.2])),7.4))
        self.assertAlmostEqual(a.score,measure(data+90.,97.4).score)
        self.assertLess(a.duration,.6)
        pending = measure(data,4.35)
        self.assertFalse(pending.closed)
        self.assertAlmostEqual(pending.right,4.35)

    def test_insufficient_or_invalid(self):
        self.assertIsNone(measure(np.empty((0,2)),1.))
        self.assertIsNone(measure(np.zeros((30,2)),.4))
        self.assertIsNone(measure(np.zeros((30,2)),16.))
        for x in (np.ones((1,3)),np.array([[2.,3.]])):
            with self.assertRaises(ValueError):
                measure(x,5.)

    def test_independent_clocks_and_negatives(self):
        name,seed = 'cross_15_750',814008
        data = background(name,seed)
        start,delay = clock(name,seed)
        self.assertEqual(start,clock(name,seed)[0])
        scene = draw(name,seed,None,None)
        for case,switch,*_ in conditions(scene,name,seed):
            self.assertAlmostEqual(start,switch-scene[2][0]['t'])
        n = max(COUNTS)
        def stream(mode):
            return observe(data,n,mode,start,delay)
        ordinary = stream('none')
        queued = stream('common')
        self.assertGreater(len(ordinary),len(stream('loss_only')))
        self.assertEqual(len(queued),len(ordinary))
        np.testing.assert_allclose((queued-ordinary).max(axis=0),delay)
        for mode in ('common','blackout'):
            self.assertGreater(measure(stream(mode),start+2.).score,8.)
        self.assertLess(len(stream('blackout')),len(ordinary))
        with self.assertRaises(ValueError):
            stream('bad')

    def test_layout_preserves_pairs_and_empty_histories(self):
        lengths = np.arange(len(CASES)*3*2)
        np.testing.assert_array_equal(layout(lengths,'others_only'),layout(lengths,'normal'))
        self.assertEqual(layout(lengths,'normal')[0],0)
        np.testing.assert_array_equal(layout(lengths,'target_only'),layout(lengths,'queue'))
        self.assertEqual(len(layout(lengths,'queue')),6)
