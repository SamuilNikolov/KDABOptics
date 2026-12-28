import unittest

import numpy as np

from . import alignment_run as study
from .alignment_report import rows
from .axle_range import far_station, tire_centres
from .axle_trials import experiment
from .axle_contrast import sky_centres, variants
from .paint_fit import (clock_from_station, fit_paint, glide_height,
                        relative_clearance, timing_residual)


class RunwayTest(unittest.TestCase):
    def data(self,perspective):
        t=np.linspace(-.6,.2,16)
        s=350+70*t
        paint=np.where(t<-.3,310.,356.)
        theta=np.arctan((t+2.6)/3.4)
        r=70*3.4/np.cos(theta)
        focal=15000*(1+.05*t)
        def pixel(x,y):
            dx=x*np.cos(theta)+y*np.sin(theta)
            z=r+perspective*(x*np.sin(theta)-y*np.cos(theta))
            return 600-100*t-focal*dx/z
        return t,pixel(12.,0.),pixel(0.,4.),pixel(0.,-4.),pixel(paint-s,11.),paint

    def fit(self,mode):
        return fit_paint(*self.data(mode),wheelbase=12.,track=8.,lateral=11.,
                         cross_time=3.4 if mode else None)

    def test_panning_zooming_pinhole(self):
        for mode in (False,True):
            fit=self.fit(mode)
            self.assertAlmostEqual(fit.speed,70.,places=4)
            self.assertAlmostEqual(fit.contact_station,350.,places=4)
            self.assertLess(fit.residual_rms,1e-4)

    def test_clock_is_consumed(self):
        fit=self.fit(True)
        clk=clock_from_station(fit,10.,-350.)
        self.assertAlmostEqual(timing_residual(fit,10.,-350.,clk),0.)
        self.assertAlmostEqual(timing_residual(fit,10.,-350.,clk-1.),70.,places=4)

    def test_invalid_projection(self):
        t,n,l,r,u,s=self.data(True)
        with self.assertRaises(ValueError):
            fit_paint(t,n,r,l,u,s,wheelbase=12.,track=8.,lateral=11.)

    def test_wheel_pair_or_abstention(self):
        img=np.full((200,1000),220,np.uint8)
        for x in [400,600]:
            img[130:150,x-16:x+17]=0
        self.assertEqual(tire_centres(img,[0,0,1000,150]),(400.,600.,149))
        img[130:150,784:817]=0
        self.assertIsNone(tire_centres(img,[0,0,1000,150]))

    def test_far_only(self):
        dist=np.array([500.,800.,1100.])
        span=20000*8*dist/(dist**2+230**2)
        np.testing.assert_allclose(far_station(span,8,20000,230,100),100-dist)
        with self.assertRaises(ValueError):
            far_station(400,8,20000,230,100)

    def test_ground(self):
        np.testing.assert_allclose(relative_clearance([84,53],[24,23],[60,60],1),[.5,0])
        h=glide_height(np.array([-1,0,1,2,4,5]),60)
        self.assertTrue(np.all(np.diff(h)>=0))
        self.assertAlmostEqual(h[0],0.)
        self.assertAlmostEqual(h[3],4*h[2])

    def test_known_zoom(self):
        distance=np.linspace(800.,500.,21)
        focal=np.linspace(12000.,13000.,21)
        width=focal*8*distance/(distance**2+200**2)
        np.testing.assert_allclose(far_station(width,8,focal,200,0),-distance)
        study={r['condition']:r for r in experiment(32)}
        self.assertEqual(study['ideal']['used'],32)
        self.assertLess(study['mixed_zoom_log']['median_abs_speed_kt'],
                        study['mixed']['median_abs_speed_kt'])

    def test_brightness_compensation(self):
        img=np.full((240,1000),160,np.uint8)
        for x in [400,600]:
            img[120:150,x-16:x+17]=30
        for name,frame in variants(img):
            hit=sky_centres(frame,[0,0,1000,150])
            if name=='flat':
                self.assertIsNone(hit)
            else:
                self.assertEqual(hit,(400.,600.,149))
        img[190:211,550:700]=20
        self.assertIsNone(sky_centres(img,[0,0,1000,150]))
        self.assertIsNone(sky_centres(img[:180],[0,0,1000,150]))

    def test_contrast_requires_bytes(self):
        with self.assertRaises(ValueError):
            tire_centres(np.ones((120,300)),[0,0,300,70],threshold=None)


class ClockTest(unittest.TestCase):
    def test_known_shift(self):
        t=np.arange(16,dtype=float)
        c=np.arange(-2,18,.05)
        def pos(ts):
            return np.stack([50*ts,ts*0+900,ts*0+50],axis=1)
        ray=pos(c)
        ray/=np.linalg.norm(ray,axis=1,keepdims=True)
        vel=np.tile([50,0,0],(len(t),1))
        y,ok,truth,_=study.grid((c+.25,ray,c>0),t,pos(t),np.zeros(3),vel)
        for shift in (-35,0,35):
            result={key:(study.OFFSETS[k],est) for key,k,est,use in
                    study.solve(y+shift*(t>=8),ok,t)}
            for key in ('prefix','difference'):
                self.assertAlmostEqual(result[key][0],.25)
                self.assertAlmostEqual(result[key][1],shift,places=4)
        self.assertTrue(truth[120,10])

    def test_radial_motion_rejected(self):
        t=np.arange(16,dtype=float)
        rays=np.tile([1,0,0],(len(t),1))
        _,ok,_,_=study.grid((t,rays,t>=0),t,100*rays,np.zeros(3),70*rays)
        self.assertFalse(ok.any())

    def test_unscored_is_missing(self):
        data=np.zeros((len(study.NAMES),len(study.CASES),len(study.SIZES),3,4,10))
        data[...,0]=1
        r=next(rows(1,data))
        self.assertEqual(r['coverage'],0.)
        self.assertIsNone(r['alert_rate'])
