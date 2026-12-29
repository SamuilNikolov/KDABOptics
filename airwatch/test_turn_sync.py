import unittest

import numpy as np

from .turn_sync import Correction, align, equations, estimate, points, spin, unit


class SyncTests(unittest.TestCase):
    def test_geometry_and_signs(self):
        eyes=np.array([[0.,0.,0.],[30.,220.,50.]])
        t=np.arange(230)/30.
        def target(t):
            return np.column_stack((1200.+45.*t,190.+2.5*t*t,190.+.75*t))
        u=unit(target(t)-eyes[0])
        for age,angle in [(.02,.01),(-.02,0.),(0.,-.01)]:
            v=spin(unit(target(t-age)-eyes[1]),-angle)
            result=estimate(equations(eyes,u,v))
            self.assertEqual(result.reason,'accepted')
            self.assertAlmostEqual(result.age_s,age,delta=.0005)
            self.assertAlmostEqual(result.heading_deg,angle,delta=.0004)
            out,flags=points(eyes,u,v,Correction(0,'known',age,angle))
            self.assertFalse(flags[2:-2].any())
            np.testing.assert_allclose(out[2:-2],target(t)[2:-2],atol=.03)

    def test_insufficient_geometry(self):
        for r,reason in [(np.ones((3,3)),'short'),(np.ones((40,3)),'rank'),
                         (np.column_stack((np.ones(50),np.arange(50),np.ones(50))),'limit')]:
            result=estimate(r)
            self.assertEqual(result.reason,reason)
            self.assertEqual((result.age_s,result.heading_deg),(0.,0.))
        with self.assertRaises(ValueError):
            estimate(np.full((60,3),np.inf))
        with self.assertRaises(ValueError):
            equations(np.zeros((2,3)),np.ones((30,3)),np.ones((30,3)))

    def test_missing_and_grid(self):
        x=np.tile([0.,1.,0.],(12,1))
        x[6]=np.nan
        for age,missing in [(0.,[6]),(.02,[5,6,11]),(-.02,[0,6,7]),(1./30,[5,11])]:
            q=align(x,age,0.)
            self.assertEqual(np.where(~np.isfinite(q).all(1))[0].tolist(),missing)
        with self.assertRaises(ValueError):
            align(x,.061,0.)
        with self.assertRaises(ValueError):
            align(x,0.,np.nan)

    def test_two_exposure_buffer(self):
        x=unit(np.random.default_rng(15).normal(size=(80,3)))
        for shift in [-.06,-.02,0.,.02,.06]:
            a=align(x,shift,.02)
            b=align(x[:52],shift,.02)
            np.testing.assert_allclose(a[:50],b[:50],equal_nan=True)


if __name__=='__main__':
    unittest.main()
