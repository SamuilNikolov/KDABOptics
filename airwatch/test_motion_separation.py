import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from . import motion_separation as motion


class MotionTests(unittest.TestCase):
    def test_window_pairing(self):
        with patch.object(motion.run,'stopped',return_value=False):
            rows = motion.study(Path('unused'),25,float('inf'))
        self.assertEqual(len(rows),320)
        for row in rows:
            self.assertEqual(row['shift']+row['age']+row['abstain'],25)
            if row['samples']==4:
                self.assertEqual(row['delta_vs_four_pp'],0.)
                self.assertEqual(row['paired_se_pp'],0.)

    def test_nominal_speed(self):
        for config in motion.MOTION.values():
            p,v = motion.path(np.array([-.001,0.,.001]),.1,*config)
            np.testing.assert_allclose((p[2]-p[0])/.002,v[1],atol=1e-6)
            self.assertAlmostEqual(np.linalg.norm(v[1]),60.)
            self.assertAlmostEqual(np.hypot(np.linalg.norm(p[1]),80.),1800.)

    def test_equivalent_arms(self):
        rows = dict(motion.observations(10,25,1.,'straight'))
        for label in ['stale_position','stale_both']:
            for a,b in zip(rows['shift'],rows[label],strict=True):
                np.testing.assert_array_equal(a,b)

    def test_no_future(self):
        rows = dict(motion.observations(10,25,.1,'brake'))
        a = rows['shift']
        before = motion.costs(*(v[:,:4] for v in a),'current')
        for v in a:
            v[:,4:] = 0.
        after = motion.costs(*(v[:,:4] for v in a),'current')
        for x,y in zip(before,after,strict=True):
            np.testing.assert_array_equal(x,y)

    def test_ideal_acceleration(self):
        t = np.arange(8,dtype=float)[None,:]
        point,v = motion.path(t,1.,2.,0.)
        u = motion.unit(point)
        normal = np.stack([u[...,1],-u[...,0]],axis=-1)
        old,slow = motion.path(t-.5,1.,2.,0.)
        moved = point-30.*motion.unit(v)
        for source,speed,rule,true in [(moved,v,'current',1),(old,v,'current',-1),
                                      (old,slow,'delayed',-1)]:
            scores = motion.costs(t,np.ones_like(t,bool),normal,source,speed,rule)
            self.assertLess(abs(min(scores[2][0],scores[3][0])),1e-8)
            self.assertEqual(motion.decision(scores,0.)[0],true)

    def test_no_evidence(self):
        data = next(motion.observations(75,5,.1,'turn6'))[1]
        data[1][:] = False
        scores = motion.costs(*data,'current')
        np.testing.assert_array_equal(motion.decision(scores,0.),np.zeros(5))
