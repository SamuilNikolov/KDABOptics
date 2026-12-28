import unittest
import numpy as np

from optics import Lens,axes
from .camera_geometry_replay import perturb,reconstruct
from .optical_span_trials import score


class Geometry(unittest.TestCase):
    def setUp(self):
        def camera(x):
            lens=Lens(None,dict(size=[1280,720],principal_px=[639.5,359.5],
                                projection=1,k=[0.]*4,fov=14.,fit=1))
            lens.eye=np.array([x,0.,0.])
            lens.R=axes(0.)
            return lens
        self.a,self.b=camera(-15.),camera(15.)
        self.axis=np.array([0.,1.,0.])
        self.point=np.array([[3.,1100.,8.]])
        self.uv=np.stack([x.project(self.point)[0] for x in (self.a,self.b)])

    def rec(self,case,value):
        a,b=perturb(self.a,self.b,self.axis,case,value)
        pts,ok=reconstruct(a,b,self.uv)
        self.assertTrue(ok.all())
        return pts

    def test_origin_and_spacing(self):
        np.testing.assert_allclose(self.rec('nominal',0.),self.point,atol=.001)
        np.testing.assert_allclose(self.rec('origin_m',5.),self.point+5.*self.axis,atol=.001)
        expected=self.a.eye+(self.point-self.a.eye)*31./30.
        np.testing.assert_allclose(self.rec('spacing_m',1.),expected,atol=.001)
        np.testing.assert_allclose(self.b.eye,[15.,0.,0.])

    def test_angles(self):
        self.assertGreater(abs(self.rec('yaw_deg',.02)[0,1]-1100.),10.)
        self.assertGreater(self.rec('pitch_deg',.1)[0,2],8.5)
        np.testing.assert_allclose(self.b.R,axes(0.))
        with self.assertRaises(ValueError):
            self.rec('origin_m',9.)

    def test_error_fraction(self):
        for bad in (0.,-1.,1.1,float('nan')):
            with self.assertRaises(ValueError):
                perturb(self.a,self.b,self.axis,'yaw_deg',.02,factor=bad)
        a,b=perturb(self.a,self.b,self.axis,'spacing_m',-1.,factor=.1)
        self.assertAlmostEqual(np.linalg.norm(a.eye-b.eye),29.9)
        _,b=perturb(self.a,self.b,self.axis,'zoom_pct',1.,factor=.25)
        self.assertAlmostEqual(b.f/self.b.f,1.0025)
        _,b=perturb(self.a,self.b,self.axis,'yaw_deg',.02,factor=.25)
        self.assertAlmostEqual(np.rad2deg(np.arccos(((b.R@self.b.R.T).trace()-1.)/2.)),.005,6)

    def test_intrinsic(self):
        f=self.b.f
        self.assertGreater(abs(self.rec('zoom_pct',5.)[0,1]-1100.),10.)
        self.assertEqual(self.b.f,f)

    def test_controls(self):
        fit=(self.point[0],70.*self.axis)
        def audit(delay,wrong=False):
            return score(fit,wrong,1.,fit[0]-delay*self.axis,self.axis)
        self.assertEqual(audit(40.)['straddles'],1)
        self.assertEqual(audit(120.)['ahead'],1)
        self.assertEqual(audit(-40.)['behind'],1)
        self.assertEqual(audit(120.,True)['unsupported'],1)
        self.assertEqual(score(None,False,1.,None,None)['missing'],1)
