import unittest

import numpy as np

from .clock_profile import profile


def measurements(turn=False,bias=(0,0,0),shift=0.):
    t = np.linspace(0,15,76)
    w = .24 if turn else 0.
    p = np.stack((50.*t if not turn else 200.*np.sin(w*t),
                  1200.+200.*np.cos(w*t),60.+t),axis=1)
    v = np.stack((50.+0.*t if not turn else 200.*w*np.cos(w*t),
                  -200.*w*np.sin(w*t),np.ones_like(t)),axis=1)
    depth = np.linalg.norm(p,axis=1,keepdims=True)
    r = p/depth
    dr = (v-r*np.sum(r*v,axis=1,keepdims=True))/depth
    return t,r,dr,p+bias+v*shift


class ProfileTest(unittest.TestCase):
    def test_straight_motion_timing_alias(self):
        a = profile(*measurements(shift=-.2))
        np.testing.assert_allclose(a['interval_s'],[-.25,.25])
        self.assertAlmostEqual(a['clock_only_s'],-.2,delta=.003)
        self.assertFalse(a['shift_excludes_zero'])
        self.assertNotIn('enu_m',a)

    def test_signed_time_and_translation(self):
        for sign in (-1,1):
            x = profile(*measurements(True,(0,0,8),sign*.18),sigma=.25,random_deg=.002)
            self.assertTrue(x['shift_excludes_zero'])
            self.assertAlmostEqual(x['profile_s'],sign*.18,delta=.005)
            self.assertGreater(x['position_score'],5.)
            self.assertLess(x['joint_cost'],x['position_cost'])
            np.testing.assert_allclose(x['enu_m'],[0,0,8],atol=.2)

    def test_domain_and_stationary(self):
        t,r,v,p = measurements(True,shift=.4)
        a = profile(t,r,v,p,bound=.1)
        self.assertAlmostEqual(a['profile_s'],.1)
        self.assertAlmostEqual(a['interval_s'][1],.1)
        r[:] = [0,1,0]
        v[:] = 0
        a = profile(t,r,v,p)
        self.assertEqual(a['rank'],2)
        self.assertEqual(a['interval_s'],[-.25,.25])
        self.assertNotIn('enu_m',a)

    def test_validity(self):
        t,r,v,p = measurements()
        self.assertEqual(profile(t,-r,v,p)['status'],'outside_geometry')
        self.assertEqual(profile(t[:3],r[:3],v[:3],p[:3])['status'],'warmup')
        for kw in (dict(sigma=0),dict(bound=-.1),dict(rho=1)):
            with self.assertRaises(ValueError):
                profile(t,r,v,p,**kw)
        with self.assertRaises(ValueError):
            profile(t[::-1],r,v,p)
