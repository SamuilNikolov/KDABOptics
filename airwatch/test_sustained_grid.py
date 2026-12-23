import unittest

import numpy as np

from .gap_evidence import Packet
from .persistent_support import Observer, POLICIES
from .sustained_grid import run
from .test_dose_grid import inputs


class GridTests(unittest.TestCase):
    def test_replay_every_vote_and_direction(self):
        t,r,p = inputs(160)
        # Long, clear yet sub-Peak discrepancies with reversals.
        p[:,:30,2] += 15.
        p[:,85:124,2] -= 20.
        p[:,125:,0] += 17.
        _,active = run(t,r,p)
        for j,points in enumerate(p):
            monitor = Observer()
            expected = []
            for i,(s,ray,x) in enumerate(zip(t,r,points,strict=True)):
                p0 = Packet(s,s+.01,x,i,dict(track=1,eye_enu=[0.,0.,0.],ray_enu=ray),1)
                expected.append(monitor.push(p0)[1])
            for k in POLICIES:
                np.testing.assert_array_equal(active[k][j],[a[k] for a in expected])
        self.assertTrue(np.any(active['nominal11'] & ~active['peak']))
        self.assertTrue(np.all(active['nominal11']>=active['nominal21']))

    def test_no_future_or_intervention_leakage(self):
        t,r,p = inputs()
        _,all_rows = run(t,r,p)
        for n in (6,11,19,21,37,114):
            _,part = run(t[:n],r[:n],p[2:,:n])
            for k in POLICIES:
                np.testing.assert_array_equal(part[k][0],all_rows[k][2,:n])
