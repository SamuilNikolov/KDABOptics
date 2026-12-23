import json
import math
import unittest

import numpy as np

from .clock_motion import MODES,compare,envelope,whiten
from .clock_profile import profile


class MotionClockTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(974)
        self.t = np.arange(151)*.2 + self.rng.uniform(-.01,.01,151)
        self.r = np.column_stack((np.sin(.04*self.t),np.cos(.04*self.t),np.zeros(151)))
        self.v = .04*np.column_stack((self.r[:,1],-self.r[:,0],np.zeros(151)))
        self.d = 1200.+3.*self.t
        self.p = self.d[:,None]*self.r
        self.b = np.stack((self.v/.04,np.cross(self.v/.04,self.r)),axis=1)

    def test_innovations_equal_dense_noise(self):
        x = self.rng.normal(size=(len(self.t)*2,14))
        for rho,random,fixed in [(.9,.02,.015),(.6,0.,0.),(0.,.05,.15)]:
            y = whiten(self.t,self.b,self.d,x,sigma=3.,rho=rho,random_deg=random,fixed_deg=fixed)
            design = self.b.reshape(-1,3)
            t = np.repeat(self.t,2)
            noise = 9.*rho**(np.abs(t[:,None]-t[None,:])/.2)*(design@design.T)
            shared = np.kron((self.d*math.radians(fixed))[:,None],np.eye(2))
            noise += shared@shared.T
            noise.flat[::len(t)+1] += np.repeat((self.d*math.radians(random))**2,2)
            expected = np.linalg.solve(np.linalg.cholesky(noise),x)
            np.testing.assert_allclose(y,expected,rtol=1.e-10,atol=1.e-10)

    def test_baseline_and_camera_drift(self):
        p = self.p+.2*self.d[:,None]*self.v+self.rng.normal(0.,.2,self.p.shape)
        a = compare(self.t,self.r,self.v,p,sigma=.5)
        b = profile(self.t,self.r,self.v,p,sigma=.5)
        result = a['models']['constant']
        self.assertAlmostEqual(result['best_s'],b['profile_s'],places=8)
        np.testing.assert_allclose([result['low_s'],result['high_s']],b['interval_s'],atol=1.e-8)
        self.assertGreater(result['low_s'],0.)
        # Apparent image motion is also linear in time on this path.
        self.assertEqual([a['low_s'],a['high_s']],[-.25,.25])
        json.dumps(a,allow_nan=False)

    def test_all_motion_hypotheses_required(self):
        fits = {k:dict(status='estimated',low_s=.12,high_s=.24) for k in MODES}
        fits['camera']['low_s'] = -.1
        self.assertEqual(envelope(fits)['low_s'],-.1)
        fits['camera']['status'] = 'inconsistent'
        self.assertEqual(envelope(fits)['low_s'],.12)
        self.assertEqual(envelope({k:dict(status='inconsistent') for k in MODES})['status'],'inconsistent')
        with self.assertRaises(ValueError):
            envelope({})

    def test_ineligible_samples(self):
        self.assertEqual(compare(self.t,self.r,self.v,-self.p)['status'],'outside_geometry')
        self.assertEqual(compare(self.t[:6],self.r[:6],self.v[:6],self.p[:6])['status'],'warmup')
        with self.assertRaises(ValueError):
            compare(self.t[::-1],self.r,self.v,self.p)
