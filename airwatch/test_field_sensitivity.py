"""Known camera geometry, independent of aircraft reports and recording files."""
import unittest

import numpy as np

from .field_sensitivity import CASES,residuals
from .geometry import unit


class FieldTests(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(31)/30+12
        self.eye = np.array([4.,7.,2.])
        self.p = self.eye+np.tile([0.,1000.,0.],(31,1))
        self.rays = unit(self.p-self.eye)

    def test_stationary_target(self):
        got = {(key,offset):errors for key,offset,_,errors in
               residuals(self.t,self.p,self.eye,self.rays)}
        self.assertEqual(len(got),len(CASES))
        for k in (('reference',0),('clock_ms',100),('clock_ms',-100),('north_m',3)):
            np.testing.assert_allclose(got[k],0)
        for k in (('up_m',-3),('east_m',3)):
            np.testing.assert_allclose(got[k],np.rad2deg(np.arctan(.003)))
        np.testing.assert_allclose(got['yaw_deg',-.1],.1)

    def test_signed_yaw(self):
        a = np.radians(.05)
        self.rays[:] = [-np.sin(a),np.cos(a),0]
        got = {offset:errors for key,offset,_,errors in
               residuals(self.t,self.p,self.eye,self.rays) if key=='yaw_deg'}
        np.testing.assert_allclose(got[.05],0,atol=1e-10)
        np.testing.assert_allclose(got[-.05],.1)

    def test_interpolation_and_fixed_support(self):
        self.p[:,0] += (self.t-self.t[15])*70
        self.rays = unit(self.p-self.eye)
        self.rays[10] = np.nan
        for key,offset,valid,errors in residuals(self.t,self.p,self.eye,self.rays):
            self.assertEqual(valid.sum(),24)
            self.assertFalse(valid[10])
            if key=='clock_ms':
                self.assertAlmostEqual(errors[11],np.rad2deg(np.arctan(abs(offset)*70/1e6)),places=8)

    def test_invalid_measurements(self):
        for invalid in (self.rays*2,self.rays*np.nan,np.full_like(self.rays,np.inf)):
            with self.assertRaises(ValueError):
                list(residuals(self.t,self.p,self.eye,invalid))
        self.t[13] += .02
        with self.assertRaises(ValueError):
            list(residuals(self.t,self.p,self.eye,self.rays))
