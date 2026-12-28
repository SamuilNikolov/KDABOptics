import unittest

import numpy as np

from .report_frontier import frontier
from .report_timing import check


class ReportFrontier(unittest.TestCase):
    def test_constant_speed_exact_solution(self):
        # For fixed v the common intercept has to intersect all the
        # intervals around station - v*time, widened by v*time_radius.
        t=np.array([0.,5.,12.,20.])
        x=np.array([2.,108.,233.,407.])
        for radius in (0.,.01,.25,.5):
            witness=frontier(t,x,20.,20.,radius)
            self.assertAlmostEqual(witness.station_radius_m,
                                   max(0.,np.ptp(x-20.*t)*.5-20.*radius))

    def test_shared_interior_correction(self):
        r=frontier([0,1,2],[0,10,20],1.,2.,0.)
        self.assertAlmostEqual(r.station_radius_m,8.)
        np.testing.assert_allclose(r.station_changes_m,[8.,0.,-8.])

    def test_matches_time_only(self):
        rng=np.random.default_rng(368)
        for _ in range(16):
            t=np.cumsum(rng.uniform(.5,3.,6))
            x=np.cumsum(rng.uniform(10.,260.,6))
            lo=rng.uniform(20.,50.,5)
            hi=lo+rng.uniform(1.,50.,5)
            r=check(t,x,lo,hi).min_radius_s
            self.assertAlmostEqual(frontier(t,x,lo,hi,r).station_radius_m,0.,places=5)
            if r>.01:
                self.assertGreater(frontier(t,x,lo,hi,r-.01).station_radius_m,.001)

    def test_witness(self):
        # Handle apparent backwards movement without swapping the samples.
        t,x=np.array([0.,2.,3.]),np.array([0.,60.,45.])
        w=frontier(t,x,[12.,10.],[25.,15.],1.)
        dt=np.diff(t+w.time_changes_s)
        dx=np.diff(x+w.station_changes_m)
        self.assertTrue((dt>=-1.e-8).all())
        self.assertTrue((dx>=[12.,10.]*dt-1.e-8).all())
        self.assertTrue((dx<=[25.,15.]*dt+1.e-8).all())
        self.assertLessEqual(abs(w.time_changes_s).max(),1.)
        self.assertAlmostEqual(abs(w.station_changes_m).max(),w.station_radius_m)

    def test_reject(self):
        for t,x,lo,hi,r in [([0],[1],1,2,1),([0,1],[1],1,2,0),([0,1],[1,2],1,2,-1),
                            ([1,0],[0,1],1,2,1),([0,1],[0,1],2,1,1),
                            ([0,1],[0,np.nan],1,2,1),([0,1],[0,1],0,2,1)]:
            with self.assertRaises(ValueError):
                frontier(t,x,lo,hi,r)
