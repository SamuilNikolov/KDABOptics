import unittest

import numpy as np

from .axis_profile import compare,edges,intervals,profile
from .clock_profile import profile as baseline


class AxisProfileTests(unittest.TestCase):
    def test_continuous_extrema_including_boundary(self):
        for gradient,lo,hi in [(0.,-.2,.2),(20.,0.,.15),(-40.,-.13,0.)]:
            d = np.linspace(lo,hi,100001)
            center = 8.-24.*d
            radius = 1.5*np.sqrt(9.-gradient*d-180.*d*d)
            expected = ((center-radius).min(),(center+radius).max())
            got = edges(8.,-24.,1.5,lo,hi,0.,gradient,180.,9.)
            np.testing.assert_allclose(got,expected,atol=1.e-7,rtol=0)
        self.assertEqual(edges(4.,10.,1.,-.2,.2,0.,0.,0.,9.),(-1.,9.))
        with self.assertRaises(ValueError):
            edges(0.,0.,1.,-1.,1.,0.,0.,200.,1.)

    def test_missing_horizontal_axis_still_allows_height(self):
        t = np.arange(31)/5.
        rays = np.tile([0.,1.,0.],(len(t),1))
        points = rays*2000.+[10.,150.,-10.]
        rates = np.tile([.025,0.,0.],(len(t),1))
        r = profile(t,rays,rates,points,sigma=1.)
        self.assertEqual(r['rank'],2)
        self.assertEqual(r['axes']['north'],dict(status='unbounded'))
        self.assertEqual(r['axes']['up']['sign'],-1)
        self.assertEqual(r['axes']['east']['sign'],0)
        self.assertAlmostEqual(r['axes']['up']['estimate_m'],-10.)
        self.assertEqual(profile(t,rays,rates,points,sigma=1.,bound=0.)['axes']['east']['sign'],1)
        self.assertEqual(profile(t,rays,rates,-points)['status'],'outside_geometry')
        self.assertEqual(profile(t[:10],rays[:10],rates[:10],points[:10])['status'],'warmup')
        with self.assertRaises(ValueError):
            profile(t,rays,rates,points,sigma=-1.)

    def test_same_clock_optimum_and_scatter(self):
        rng = np.random.default_rng(334)
        t = np.arange(51)/5.
        base = np.column_stack([50.*t,1700.+t*t,40.+t])
        depth = np.linalg.norm(base,axis=1)
        rays = base/depth[:,None]
        rates = np.gradient(rays,t,axis=0)
        for shift in (-.5,0.,.12,.5):
            points = base+rates*(depth*shift)[:,None]+[20.,-10.,5.]+rng.normal(0.,.3,base.shape)
            a = baseline(t,rays,rates,points,sigma=1.)
            b = profile(t,rays,rates,points,sigma=1.)
            self.assertAlmostEqual(a['joint_cost'],b['loss'])
            self.assertAlmostEqual(a['profile_s'],b['best_s'])
            self.assertAlmostEqual(a['scatter'],b['scatter'])
            np.testing.assert_allclose(a['interval_s'],[b['low_s'],b['high_s']],atol=1.e-8)
            for axis in b['axes'].values():
                self.assertLessEqual(axis['low_m'],axis['estimate_m'])
                self.assertGreaterEqual(axis['high_m'],axis['estimate_m'])

    def test_reject_scatter_and_no_minimum_norm_fallback(self):
        a = np.tile([[1.,-1.,0.],[0.,0.,1.]],(12,1))
        z = a@np.array([40.,30.,10.])
        r = intervals(a,np.zeros(len(z)),z)
        self.assertEqual(r['axes']['east']['status'],'unbounded')
        self.assertEqual(r['axes']['north']['status'],'unbounded')
        self.assertEqual(r['axes']['up']['sign'],1)
        z[0] += 100.
        self.assertEqual(intervals(a,np.zeros(len(z)),z)['status'],'inconsistent')

    def test_profiled_drift_and_null_design(self):
        t = np.arange(151)/5.-15.
        base = np.column_stack([50.*t,2000.+.3*t*t,200.+t])
        rays = base/np.linalg.norm(base,axis=1)[:,None]
        rates = np.gradient(rays,t,axis=0)
        points = base+[0.,0.,10.]+t[:,None]*[2.,-.9,0.]
        models = compare(t,rays,rates,points,sigma=1.,bound=0.)
        for name in ('horizontal','linear'):
            x = models[name]
            self.assertAlmostEqual(x['axes']['up']['estimate_m'],10.)
            self.assertAlmostEqual(x['loss'],0.)
            self.assertLess(x['loss'],models['constant']['loss'])
        a = np.tile(np.eye(3),(10,1))
        r = intervals(a,np.zeros(len(a)),a[:,0],nuisance=a)
        self.assertEqual(r['rank'],0)
        self.assertEqual(r['nuisance_rank'],3)
        self.assertTrue(all(v['status']=='unbounded' for v in r['axes'].values()))
        with self.assertRaises(ValueError):
            compare(t,rays,rates,points,models=['unknown'])
