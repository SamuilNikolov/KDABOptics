import unittest

import numpy as np

from . import landmark_trials as marks
from .test_optical_guard import scene


class LandmarkTests(unittest.TestCase):
    def test_median_and_wraparound(self):
        v = np.array([-179.99,179.99,0.,90.,-60.])
        x = (v[None,:]+.25+180.)%360.-180.
        x[0,0] += 1.
        self.assertAlmostEqual(marks.estimate(v,x)[0],.25)
        self.assertAlmostEqual(marks.estimate(v,x,False)[0],.45)
        x[0,:3] = np.nan
        self.assertTrue(np.isnan(marks.estimate(v,x)[0]))

    def test_delivery_causality_and_expiry(self):
        stamps = np.array([1.,1.5,2.])
        times = np.array([.8,1.,1.5,1.8,2.2,2.5])
        values = np.array([.1,np.nan,.2])
        out = marks.apply(times,stamps,values,.5)
        np.testing.assert_equal(out,[0.,0.,.1,.1,0.,.2])
        np.testing.assert_equal(out[:-1],marks.apply(times[:-1],stamps[:2],values[:2],.5))
        np.testing.assert_equal(marks.apply(times,stamps,values*np.nan,.5),0.)
        with self.assertRaises(ValueError):
            marks.apply(times,stamps,values,-.1)

    def test_separate_rotation_and_capture_clock(self):
        s = scene()
        yaw = marks.rotated(s,np.full(len(s[2]),90.))
        self.assertEqual(yaw[3],s[3])
        self.assertAlmostEqual(yaw[2][0]['observations'][0]['ray_enu'][1],1.)
        self.assertEqual(yaw[5][2][0],s[5][2][0])
        self.assertIs(yaw[5][2][1],yaw[2][2])
        self.assertEqual(s[2][0]['observations'][0]['ray_enu'],[1.,0.,0.])

    def test_no_correction_before_a_reference_arrives(self):
        t = np.arange(480)/30.
        a = marks.profiles(t,5.,'demo',1,1)
        self.assertEqual(tuple(a),marks.CASES)
        self.assertEqual(a['median'][0],0.)
        self.assertAlmostEqual(a['median'][150]-a['quiet'][150],.25)
        self.assertAlmostEqual(a['median'][151],a['quiet'][151])
        np.testing.assert_equal(a['median'],a['older'])
        self.assertAlmostEqual(a['survey'][151]-a['median'][151],-.12)
