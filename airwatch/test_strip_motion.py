import unittest

import numpy as np

from .strip_motion import strip, estimate, compare, closure
from .strip_trials import randomize, QUERIES
from .check_strip_motion import ROOT, verify, summarize


class StripMotionTest(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(0,16,.0333333333)
        self.plane = strip([0,0],[2,0])
        self.eye = np.array([0.,-200.,25.])
        self.queries = np.arange(2,14.1,.1)
        self.other = strip([0.,-500.],[1,0])

    def track(self, offset=0., cut=False, extra=None):
        t = self.t
        if cut:
            t = t[abs(t-8.)>1.]
        x = self.x(t)
        if extra is not None:
            x += extra(t)
        p = np.stack([x,t*0+offset,self.z(t)],axis=1)
        ray = p-self.eye
        return t,ray/np.linalg.norm(ray,axis=1)[:,None]

    @staticmethod
    def x(t):
        return -1500+48*t+.5*t**2

    @staticmethod
    def z(t):
        return 70-3.*t+.025*t**2

    def solve(self,**kwargs):
        return estimate(*self.track(**kwargs),self.eye,[self.other,self.plane],self.queries)

    def test_exact_constant_acceleration(self):
        result = self.solve()
        self.assertIs(result.strip,self.plane)
        self.assertTrue(result.valid.all())
        np.testing.assert_allclose(result.station,self.x(self.queries),atol=1.e-6)
        np.testing.assert_allclose(result.speed,48+self.queries,atol=1.e-6)
        np.testing.assert_allclose(result.up,self.z(self.queries),atol=1.e-6)
        self.assertLess(closure(result),1.e-6)

    def test_ambiguous_direction(self):
        t,r = self.track()
        also = strip([0.,10.],[1.,0.])
        self.assertIsNone(estimate(t,r,self.eye,[self.plane,also],self.queries))
        self.assertIsNone(estimate(t,r,self.eye,[self.other],self.queries))
        rays = np.tile([1.,0.,0.],(len(t),1))
        self.assertIsNone(estimate(t,rays,self.eye,[self.plane],self.queries))

    def test_blind_to_constant_lateral_error(self):
        result = self.solve(offset=5.)
        self.assertGreater(np.mean(abs(result.station-self.x(self.queries))),20.)
        self.assertLess(closure(result),1.e-6)

    def test_jump_and_missing_frames(self):
        result = self.solve(extra=lambda t:50.*np.clip((t-6.5)/3.,0.,1.))
        self.assertGreater(closure(result),15.)
        cut = self.solve(cut=True)
        self.assertFalse(cut.valid[np.argmin(abs(self.queries-8.))])
        self.assertTrue(np.isnan(cut.station[~cut.valid]).all())

    def test_clock_only_consumes_prefix(self):
        t = np.array([2.,3.,4.,5.,10.,11.,12.,13.])
        v = 30.+t
        values = np.array([0.,40.,-40.])[:,None]*(t>=8.)+v*.3
        usable = np.ones_like(t,dtype=bool)
        raw,adjusted = compare(values,v,t,usable)
        np.testing.assert_allclose(adjusted,[0.,40.,-40.],atol=1.e-8)
        np.testing.assert_allclose(raw-adjusted,[12.45]*3)
        usable[:2] = False
        raw,adjusted = compare(values,v,t,usable)
        self.assertTrue(np.isfinite(raw).all() and np.isnan(adjusted).all())

    def test_step_in_age_is_not_identifiable(self):
        t = np.array([2.,3.,4.,10.,11.,12.])
        v = np.full(6,50.)
        age = .8*(t>=8.)
        ok = np.ones(6,bool)
        np.testing.assert_allclose(compare(-age*v,v,t,ok),[-40.,-40.])

    def test_invalid_samples(self):
        t,r = self.track()
        for times,directions in [(t[::-1],r),(t,r*1.5),(t,r[:-1])]:
            with self.assertRaises(ValueError):
                estimate(times,directions,self.eye,[self.plane],self.queries)
        with self.assertRaises(ValueError):
            closure(self.solve(),span=.15)

    def test_partition_separation(self):
        a = randomize('example','development')
        b = randomize('example','evaluation')
        self.assertFalse(np.array_equal(a[4],b[4]))
        np.testing.assert_array_equal(b[4],randomize('example','evaluation')[4])
        self.assertTrue(np.all(abs(QUERIES[a[1]]-a[0])<=.551))

    def test_published_scores(self):
        train,_,_=verify(ROOT,'development')
        test,_,response=verify(ROOT,'evaluation')
        self.assertFalse(train & test)
        value=summarize(response,'center','clock')
        self.assertEqual(value['accurate_per_trial'],.875)
        self.assertEqual(value['controls'],2560)
        self.assertIsNone(summarize(response,'drift','closure')['shift_mae_m'])
        self.assertGreater(summarize(response,'slow','closure')['false_per_trial'],.4)
