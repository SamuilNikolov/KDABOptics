import unittest

import numpy as np

from .drift import cluster, measure, ramps
from .drift_study import pack, unpack


class DriftTests(unittest.TestCase):
    def setUp(self):
        self.t = np.tile(np.arange(13.), (3,1))

    def test_threshold_and_censoring(self):
        delta = next(x for r,p,x in ramps(6) if (r,p)==(5,25))
        self.assertEqual(list(delta[6:]), [5,10,15,20,25,25,25])
        y = np.full((3,9), 3)
        y[0,4:6] = 1
        y[1,5:8] = [0,-1,1]
        out = measure(y,self.t,6,delta)
        self.assertEqual((out['crossing_j'],out['after_slots']), (9,4))
        self.assertEqual((out['hit'],out['silent'],out['premature']), (2,1,1))
        self.assertEqual((out['clean_hit'],out['inside_after'],out['opposite']), (0,1,1))
        self.assertAlmostEqual(out['conditional_p50_s'], 1.05)
        self.assertEqual(out, measure(np.where(np.abs(y)==1, -y, y),self.t,6,-delta))

    def test_plateau_is_never_a_miss(self):
        delta = next(x for r,p,x in ramps(5) if (r,p)==(10,15))
        y = np.full((3,9),2)
        y[0,0] = 1
        y[1,1] = 1
        y[2,8] = 0
        out = measure(y,self.t,5,delta)
        self.assertEqual((out['inside_slots'],out['inside_silent'],out['premature']), (8,1,1))
        self.assertIsNone(out['missed'])
        self.assertIsNone(out['crossing_j'])

    def test_loss_count_and_edges(self):
        x = np.ones((4,13),bool)
        x[0,::2] = x[1,::2] = x[2,:] = False
        b = cluster(x, np.array([0.,.999,.1,.2]))
        np.testing.assert_array_equal(b.sum(1), x.sum(1))
        self.assertFalse(b[0,:7].any() or b[1,-7:].any())
        self.assertFalse(b[2].any())
        self.assertTrue(b[3].all())

    def test_trace_roundtrip(self):
        x = np.random.default_rng(9).integers(-1,4,(256,9))
        np.testing.assert_array_equal(unpack(pack(x)), x)
        with self.assertRaises(ValueError):
            pack(x+1)

    def test_malformed_ramp(self):
        with self.assertRaises(ValueError):
            measure(np.full((3,9),3), self.t, 6, np.arange(13))
