from dataclasses import replace
import unittest

import numpy as np

from .freshness_trials import normalize
from .kinematic_clock import Bearing,GRID,camera_normal,cap_camera,cost_bank,evaluate,infer,profile
from .kinematic_trials import analytic,geometry,track
from .kinematic_stream import stream
from .epoch_demo import events,load
from .test_gateway_bounds import target_samples


class TestKinematics(unittest.TestCase):
    def setUp(self):
        self.times = np.arange(1.,13.)
        self.active = self.times>=6.
        self.ft = np.arange(1.,12.01,.1)

    def rays(self,path):
        directions = normalize(geometry(path,'crossing')(self.ft))
        return [Bearing(t,t+.03,tuple(d)) for t,d in zip(self.ft,directions)]

    def test_constant_speed(self):
        v = np.tile([40.,0.,0.],(len(self.times),1))
        for obs in ([],self.rays('level')):
            cost,_ = profile(self.times,v,self.active,obs)
            self.assertLess(np.ptp(cost),1.e-5)
        rows = target_samples(.5,0.)
        result = infer(rows,12.,cost_bank(rows,self.rays('level'),12.,'kinematic'))
        self.assertEqual(result.sign,0)
        self.assertAlmostEqual(result.lag_width,1.36)
        self.assertAlmostEqual(result.lag,0.,places=4)

    def test_known_step(self):
        for d in (.38,-.56):
            v = np.zeros((len(self.times),3))
            v[:,0] = 40.+2.5*(self.times-d*self.active-8.)
            for rays in ([],self.rays('accelerating')):
                values,_ = profile(self.times,v,self.active,rays)
                self.assertAlmostEqual(GRID[values.argmin()],d)
                self.assertAlmostEqual(values.min(),0.,places=4)

    def test_position_elimination(self):
        rays = self.rays('curved')
        centre = float(self.times.mean())
        m,recover = camera_normal(rays,centre)
        state = np.array([40.,1.6*(centre-8),0.,0.,1.6,0.])
        p = geometry('curved','crossing')(np.array([centre]))[0]
        np.testing.assert_allclose(-recover@state,p,atol=1.e-5)
        self.assertAlmostEqual(state@m@state,0.,places=4)

    def test_phase_recovery(self):
        # Velocity starts 480 ms behind the optical clock and catches up.
        v = np.zeros((len(self.times),3))
        v[:,0] = 40.+2.5*(self.times-.48*(~self.active)-8.)
        rays = self.rays('accelerating')
        rss,_ = profile(self.times,v,self.active,rays,phase=True)
        fixed,_ = profile(self.times,v,self.active,rays)
        self.assertAlmostEqual(GRID[rss.argmin()],-.48)
        self.assertAlmostEqual(rss.min(),0.,places=4)
        self.assertGreater(fixed.min(),rss.min()+1.)

    def test_stream_prefix(self):
        tape = events(load('diamond'),'shift')
        outputs = list(stream('DEMO',['phase']).run(tape))
        self.assertTrue(any(r['clock'].get('phase') for r in outputs))
        prefix = list(stream('DEMO',['phase']).run(tape[:len(tape)*2//3]))
        self.assertGreater(len(prefix),5)
        self.assertEqual(prefix,outputs[:len(prefix)])

    def test_stream_missing_camera(self):
        tape = events(load('airbus'),'shift')
        outputs = list(stream('DEMO',['phase','velocity']).run(e for e in tape if e['kind']!='frame'))
        self.assertTrue(all(not r['clock'].get('phase') for r in outputs))
        self.assertTrue(any(r['clock'].get('velocity') for r in outputs))

    def test_pooling_does_not_change_gates(self):
        rows = target_samples(.4,-25.)
        results = evaluate(rows,[],12.,('velocity','pooled','capped'))
        self.assertIsNone(results['capped'])
        a,b = results['velocity'],results['pooled']
        self.assertEqual((a.low,a.high,a.sign,a.image),(b.low,b.high,b.sign,b.image))
        self.assertAlmostEqual(b.lag,0.,places=6)

    def test_capped_influence(self):
        v = {0:np.array([0.,7.,12.])},1.5
        a = {0:np.array([80.,7.,0.])},1.
        c,s = cap_camera(v,a)
        np.testing.assert_array_less(abs(c[0]-v[0][0]),4.000001)
        self.assertEqual(s,1.5)
        with self.assertRaises(ValueError):
            cap_camera(v,({1:np.zeros(3)},1.))

    def test_reject_bad_views(self):
        rays = self.rays('level')
        self.assertIsNone(camera_normal([replace(r,ray=(1.,0.,0.)) for r in rays],5.))
        with self.assertRaises(ValueError):
            camera_normal([replace(r,ray=(2.,0.,0.)) for r in rays],5.)
        with self.assertRaises(ValueError):
            profile(self.times,np.zeros((3,3)),self.active)
        self.assertIsNone(cost_bank(target_samples(.2,25.),[],10.,'kinematic'))

    def test_no_future_or_position_leakage(self):
        rows = target_samples(.3,25.)
        altered = target_samples(.3,-25.)
        rays = self.rays('level')
        extra = Bearing(7.,13.,(1.,0.,0.))
        a = cost_bank(rows,rays,10.,'kinematic')
        b = cost_bank(altered,rays+[extra],10.,'kinematic')
        self.assertEqual(a[1],b[1])
        for k in a[0]:
            np.testing.assert_array_equal(a[0][k],b[0][k])
        self.assertEqual(infer(rows,10.,a),infer(rows[:-1],10.,a))

    def test_scene_pairing(self):
        a = analytic(10,'curved','crossing')
        b = analytic(10,'curved','radial')
        self.assertEqual(len(track(a)),160)
        self.assertNotEqual(track(a)[0].ray,track(b)[0].ray)
        np.testing.assert_array_equal(a[8],b[8])
        np.testing.assert_array_equal(a[6][1],b[6][1])
