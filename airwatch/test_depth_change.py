import math
import unittest

import numpy as np

from .depth_change import COUNT, Monitor, contrast, interval
from .depth_change_trial import feed


class DepthTests(unittest.TestCase):
    def setUp(self):
        self.t = np.r_[0., .2, 10., 10.2]
        self.axes = np.tile([0.,1.],(4,1))
        self.x = np.array([520.,480.,1010.,990.])

    def check(self, y):
        return contrast(self.t,self.axes,self.x,y,2)

    def test_distinguish_additive_and_relative_bias(self):
        change = np.r_[0.,0.,150.,150.]
        additive = self.check(self.x+change+100.)
        self.assertEqual(additive['absolute']['estimate_m'],250.)
        self.assertEqual(additive['difference']['estimate_m'],150.)
        self.assertEqual(additive['ratio']['estimate_m'],50.)
        proportional = self.check(self.x*1.1+change)
        self.assertAlmostEqual(proportional['ratio']['estimate_m'],150.)
        self.assertAlmostEqual(proportional['difference']['estimate_m'],200.)
        self.assertEqual(interval(proportional['ratio'],.05,0.)['sign'],1)
        self.assertEqual(interval(proportional['ratio'],.2,0.)['sign'],0)

    def test_constant_offset_is_not_always_observable(self):
        a = self.check(self.x+150.)
        self.assertEqual(a['absolute']['estimate_m'],150.)
        self.assertEqual(a['difference']['estimate_m'],0.)
        self.assertEqual(a['ratio']['estimate_m'],-150.)
        self.assertEqual(a['ratio']['clock_mps'],300.)

    def test_noise_projection_and_sign(self):
        a = self.check(self.x-150.)
        self.assertAlmostEqual(a['absolute']['noise_m'],9.*math.sqrt(.95))
        self.axes[3] = [1.,0.]
        b = self.check(self.x-150.)
        self.assertAlmostEqual(b['absolute']['noise_m'],9./math.sqrt(2.))
        self.assertEqual(interval(b['absolute'],.1,.25)['sign'],-1)
        with self.assertRaises(ValueError):
            interval(b['absolute'],float('nan'),0.)
        with self.assertRaises(ValueError):
            self.check([0.,0.,0.,math.inf])

    def test_continuity_and_scale_support(self):
        def run(drop=(),interrupt=None):
            q = Monitor()
            for i in range(COUNT):
                t = i/5
                fit = dict(t=t,track='A',status='estimated',eye_enu=[0.,0.,0.],
                           ray_enu=[0.,1.,0.],span_m=None if i in drop else 1000.)
                if i==interrupt:
                    fit = dict(status='no_link')
                result = q.push(t,[0.,1000.+(i>32)*150.,0.],fit)
            return result
        self.assertAlmostEqual(run()['estimates']['difference']['estimate_m'],150.)
        self.assertEqual(run(interrupt=32)['status'],'warming_up')
        self.assertEqual(run((4,5,6))['status'],'insufficient_scale')
        self.assertEqual(run((4,5,7))['status'],'estimated')

    def test_separate_clock_and_spatial_doses(self):
        t = np.array([6.,7.,8.])
        p = np.tile([0.,800.,0.],(3,1))
        ray = np.tile([0.,1.,0.],(3,1))
        state = (t,t,p,p+[0.,-10.,0.],ray,np.tile([1.,0.,0.],(3,1)),p*0.,[False]*3)
        for name,dy in [('constant150',[150.]*3),('anchored150',[150.,300.,300.]),
                        ('delay150',[0.,140.,140.]),('ground150',[0.,150.,150.])]:
            actual = feed(state,name,1).points['A']
            np.testing.assert_allclose((np.asarray(actual)-p)[:,1],dy,atol=1.e-5)
