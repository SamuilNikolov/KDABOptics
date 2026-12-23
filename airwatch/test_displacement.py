import unittest

import numpy as np

from .displacement import Offset,project
from .geometry import unit


def obs(x):
    return dict(eye_enu=[0.,0.,0.],ray_enu=unit(x),track=3)


class DisplacementTests(unittest.TestCase):
    def test_clock_allowance_preserves_cross_motion(self):
        for offset,expected in [([-12.,0.,0.],False),([0.,0.,20.],True)]:
            engine = Offset(report_sigma_m=1.)
            for i in range(15):
                p = np.array([12.*i,2000.,0.])
                result = engine.step(.2*i,obs(p),p+offset)
            self.assertTrue(result['correlation_adjusted'])
            self.assertEqual(result['time_guarded'],expected)
            self.assertLessEqual(result['min_transverse_m'],result['mean_transverse_m'])
            self.assertEqual(result['assessment'],'spatial_mismatch' if expected else 'timing_ambiguous')

    def test_east_up_signs_and_radial_null(self):
        _,v,_ = project(obs([0,1,0]),[23,1300,10])
        np.testing.assert_allclose(v,[23,10])
        self.assertIsNone(project(obs([0,1,0]),[0,-100,0]))
        a = Offset()
        for i in range(24):
            result = a.step(.2*i,obs([0,1,0]),np.array([0,1300,0]))
        self.assertEqual(result['constant_offset']['status'],'unobservable')
        self.assertFalse(result['correlation_adjusted'])

    def test_noiseless_constant_translation(self):
        for rho in (0.,.9):
            bias = np.array([21.,-36.,8.])
            a = Offset(correlation=rho)
            for i in range(31):
                pos = np.array([i*22.,1200.,80+i])
                result = a.step(.2*i,obs(pos),pos+bias)
            self.assertTrue(result['correlation_adjusted'])
            fit = result['constant_offset']
            np.testing.assert_allclose(fit['enu_m'],bias,atol=1e-6)
            self.assertEqual(fit['status'],'conditional')

    def test_adjustment_and_time_gap(self):
        a = Offset()
        for i in range(15):
            result = a.step(.2*i,obs([0,1,0]),np.array([6,1000,0]))
        self.assertTrue(result['accumulated'])
        self.assertFalse(result['correlation_adjusted'])
        self.assertIsNone(a.step(4.,obs([0,1,0]),[20,1000,0])['constant_offset'])
        with self.assertRaises(ValueError):
            a.step(4.,obs([0,1,0]),[20,1000,0])

    def test_motion_along_ray_is_indistinguishable(self):
        a = Offset()
        for i in range(31):
            pos = np.array([30*i,1000.,40.])
            result = a.step(.2*i,obs(pos),pos+unit(pos)*150)
        self.assertFalse(result['correlation_adjusted'])
        # Model assumes constant ENU bias. A rotating radial bias violates it.
        np.testing.assert_allclose(result['constant_offset']['enu_m'],np.zeros(3),atol=1e-6)

    def test_invalid_input(self):
        for params in [dict(report_sigma_m=-1),dict(correlation=1.),dict(report_sigma_m=float('inf'))]:
            with self.assertRaises(ValueError):
                Offset(**params)
        with self.assertRaises(ValueError):
            project(dict(eye_enu=[0,0,0],ray_enu=[0,0,0]),[1,1,1])
