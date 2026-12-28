import unittest
import numpy as np

from .report_timing import check, interior_time


class Consistency(unittest.TestCase):
    def test_constant(self):
        r=check([0,5,10],[10,60,110],10,10)
        np.testing.assert_equal(r.feasible,[[0,0],[5,5],[10,10]])
        self.assertEqual(r.min_radius_s,0)
        np.testing.assert_equal(r.extra_station_m,[0,0])

    def test_contiguous_chain(self):
        r=check([0,1,2],[0,4,8],1,2,radius=1.)
        self.assertEqual(r.min_radius_s,1.)
        np.testing.assert_allclose(r.feasible,[[-1,-1],[1,1],[3,3]])
        self.assertIsNone(interior_time([0,1,2],[0,4,8],1,2))

    def test_middle(self):
        t,x=[0,2,10],[0,60,100]
        self.assertEqual(interior_time(t,x,10,10),(6.,6.))
        r=check(t,x,10,10,radius=1.999)
        self.assertEqual(r.min_radius_s,2.)
        self.assertTrue(np.isnan(r.feasible).all())
        np.testing.assert_equal(r.extra_station_m,[40,-40])

    def test_segment_envelopes(self):
        self.assertEqual(interior_time([0,3,10],[0,40,100],[5,10],[10,20]),(4.,7.))

    def test_invalid(self):
        for args in [([0],[0],1,2),([1,0],[3,4],1,2),([0,1],[3,2],1,2),
                     ([0,1],[3,4],0,2),([0,1],[3,4],3,2),([0,1],[3,4],1,np.nan)]:
            with self.assertRaises(ValueError):
                check(*args)
