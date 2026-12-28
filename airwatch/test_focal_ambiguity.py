import unittest

import numpy as np

from .focal_ambiguity import alternate,width,sensitivity,nose_checks
from .gear_aspect import project


class FocalAmbiguity(unittest.TestCase):
    def setUp(self):
        self.t=np.linspace(1.,21.,601)
        self.base=(2000.,68.,245.,25000.,9.)
        self.x=2000.-68.*(self.t-1.)

    def test_identical_width(self):
        for change in (-100.,-40.,0.,40.,100.):
            other=alternate(self.t,*self.base,change)
            np.testing.assert_allclose(width(other.distance_m,245.,other.focal_px,7.59),
                                       width(self.x,245.,25000.,7.59),atol=1.e-10)
            self.assertAlmostEqual(self.x[240]-other.distance_m[240],change)
            self.assertAlmostEqual(other.distance_m[-1],self.x[-1])
            self.assertAlmostEqual(other.focal_px[-1],25000.)
            self.assertAlmostEqual(other.speed_mps[-1],68.)
            self.assertAlmostEqual(other.acceleration_mps2[-1],0.)

    def test_derivatives(self):
        alt=alternate(self.t,*self.base,40.)
        def compare(a,b):
            np.testing.assert_allclose(np.gradient(a,self.t)[1:-1],b[1:-1],atol=.0002)
        compare(-alt.distance_m,alt.speed_mps)
        compare(alt.speed_mps,alt.acceleration_mps2)

    def test_irregular(self):
        inds=[0,11,123,201,259,380,576,600]
        t=self.t[inds]
        spans=width(self.x[inds],245.,25000.,7.59)+.55
        stats=list(sensitivity(t,-1800.,200.,68.,245.,25000.,7.59,9.,[-40.,0.,40.],spans))
        self.assertEqual(len(stats),3)
        self.assertTrue(all(r['max_span_change_px']==0. and r['rms_span_residual_px']==.55
                            for r in stats))
        self.assertEqual(stats[1]['max_focal_pct'],0.)
        self.assertGreater(stats[0]['probe_speed_mps'],68.)
        self.assertLess(stats[2]['probe_speed_mps'],68.)

    def test_bad_parameters(self):
        for args in [(self.t[::-1],*self.base,0.),(self.t,*self.base,900.),
                     (self.t,*self.base[:-1],20.,0.),(self.t,*self.base,np.nan)]:
            with self.assertRaises(ValueError):
                alternate(*args)
        with self.assertRaises(ValueError):
            width(10.,245.,25000.,7.59)

    def test_extra_landmark(self):
        args=245.,7.59,12.64
        x=self.x[::30]
        offset=np.arange(len(x))*7.+1050.
        l,r,n=[z*25000.+offset for z in project(x,*args,-.5)]
        good=nose_checks(x,*args,l,r,n,14)
        self.assertAlmostEqual(good['bias_deg'],-.5)
        self.assertEqual(good['fit_check_px'],0.)
        n[14:]+=2.
        later=nose_checks(x,*args,l,r,n,14)
        self.assertEqual(later['bias_deg'],good['bias_deg'])
        self.assertAlmostEqual(later['fit_check_px'],2.)
        with self.assertRaises(ValueError):
            nose_checks(x,*args,r,l,n,14)
        with self.assertRaises(ValueError):
            nose_checks(x,*args,l,r,n[:-1],14)
