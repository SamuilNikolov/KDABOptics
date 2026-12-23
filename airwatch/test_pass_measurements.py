import unittest

import numpy as np

from .pass_measurements import EYE,Noise,PROFILES,correlated,draw,innovations,on_pass
from .phase_inputs import basis
from .test_analytic_pass import EXAMPLE


class FixtureRandom:
    """Fixed fractions for arithmetic tests. No evaluation station or seed."""
    def uniform(self,a,b,size=None):
        return np.full(size,a+.25*(b-a)) if size else a+.25*(b-a)

    def choice(self,items):
        return items[0]

    def normal(self,size):
        return np.ones(size)


class PassTests(unittest.TestCase):
    def test_preserves_clock_and_geometry(self):
        z = innovations(FixtureRandom())
        sensor = Noise(position_m=0.,sight_deg=0.,alignment_deg=0.,clock_s=.04)
        scene = on_pass(EXAMPLE,z,sensor)
        np.testing.assert_allclose(scene.points+scene.noise,EXAMPLE.state(scene.t+.04)[0]+EYE)
        np.testing.assert_allclose(scene.delayed+scene.noise,EXAMPLE.state(scene.t-.16)[0]+EYE)
        np.testing.assert_allclose(scene.observed,basis(EXAMPLE.state(scene.exposure)[0]+EYE)[0])
        self.assertTrue(np.all(scene.exposure>=scene.t))
        self.assertTrue(np.all(scene.exposure-scene.t<1./30.))

    def test_matched_variation(self):
        draws = innovations(FixtureRandom())
        a = on_pass(EXAMPLE,draws,PROFILES['nominal'])
        b = on_pass(EXAMPLE,draws,PROFILES['larger'])
        c = on_pass(EXAMPLE,draws,PROFILES['persistent_optics'])
        np.testing.assert_array_equal(a.observed,b.observed)
        np.testing.assert_array_equal(a.noise,c.noise)
        np.testing.assert_allclose(a.noise*2.,b.noise)
        self.assertGreater(np.linalg.norm(a.observed-c.observed),.001)
        np.testing.assert_array_equal(draws.position,np.ones((125,3)))
        np.testing.assert_allclose(correlated(np.array([0.,.1,.3]),np.array([[2.],[0.],[0.]]),.81),
                                   [[2.],[1.8],[1.458]])

    def test_fixture_strata_and_invalid_settings(self):
        p,n = draw(FixtureRandom(),'medium','crossing','fast')
        self.assertEqual(n,0)
        self.assertEqual(p.station()['aspect_deg'],75.)
        self.assertAlmostEqual(p.ground_range_m,2025.)
        with self.assertRaises(ValueError):
            Noise(sight_rho=1.)
        with self.assertRaises(ValueError):
            innovations(FixtureRandom(),np.zeros(125))
