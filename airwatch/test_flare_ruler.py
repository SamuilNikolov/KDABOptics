import unittest

import numpy as np

from . import flare_ruler as r
from .flare_replay import estimate
from .flare_trials import render,trial


class Ruler(unittest.TestCase):
    def test_wheel_offsets_use_local_border(self):
        obs=r.Measure(.01,50.,60,np.array([[200,62,70],[400,64,69]]))
        np.testing.assert_allclose(obs.offset(),[-10,-10])
        np.testing.assert_allclose(r.gauge(obs,1.,8.),np.repeat(-.4/np.sqrt(2),2))
        with self.assertRaises(ValueError):
            r.gauge(obs,0.,8.)

    def test_requires_stable_rollout(self):
        self.assertIsNone(r.reference([]))
        self.assertIsNone(r.reference([[1,1]]*4))
        self.assertIsNone(r.reference([[k,k] for k in range(5)]))
        zero=r.reference([[-.4,-.2]]*6+[[1,1]])
        self.assertAlmostEqual(r.clearance([-.1,.1],zero),.3)
        self.assertIsNone(r.clearance([-.2,.25],zero))
        self.assertIsNone(r.clearance([-1.3,-1.1],zero))
        self.assertIsNone(r.clearance([0,0],None))
        self.assertIsNone(r.clearance([np.nan,0],zero))
        self.assertAlmostEqual(r.clearance([-.42,-.22],zero),-.02)

    def test_contact_uses_only_measurements(self):
        t=np.linspace(25.,25.62,10)
        np.testing.assert_allclose(r.descent(t,1.2*(25.67-t)),[1.2,25.67,0.],atol=1.e-9)
        for invalid in (np.zeros_like(t),t-25.,26.5-t):
            self.assertIsNone(r.descent(t,invalid))
        self.assertIsNone(r.descent(t[:5],25.4-t[:5]))
        self.assertIsNone(r.descent(t[::-1],t))

    def test_no_ground_or_partial_pair(self):
        for th in (43,None):
            self.assertIsNone(r.detect(np.zeros((180,960,3),np.uint8),th))
            self.assertIsNone(r.detect(render(11,3,'blocked')[0],th))
        with self.assertRaises(ValueError):
            r.detect(np.zeros((180,640,3),np.uint8))

    def test_pixel_geometry(self):
        for mode in (False,True):
            err,out=trial(11,'zoom',mode)
            self.assertGreaterEqual(len(err),16)
            self.assertLess(np.median(err),.04)
            self.assertLess(out[1],60.)

    def test_switched_edge_is_visible_across_frame(self):
        im=render(11,22,'switched_edge')[0]
        line=r.border(im)
        self.assertIsNotNone(line)
        self.assertGreater(line[2],70)

    def test_glare_and_streaks(self):
        for case in ('glare','rain_streaks'):
            im=render(11,3,case)[0]
            self.assertIsNotNone(r.detect(im,None))

    def test_hold_back_incomplete_sequence(self):
        t=np.arange(20)/10
        offsets={i:np.full(2,max(1.-x,0.)) for i,x in enumerate(t)}
        count,values,fit=estimate(offsets,t,range(10),range(10,20))
        self.assertEqual((count,len(values)),(10,10))
        self.assertAlmostEqual(fit[1],1.)
        _,values,fit=estimate(offsets,t,range(10),range(10,14))
        self.assertFalse(values)
        self.assertIsNone(fit)
        for order in ([9,11,12],[11,11,12],[13,12,11]):
            with self.assertRaises(ValueError):
                estimate(offsets,t,range(10),order)

    def test_wrong_reference_can_survive_dispersion_check(self):
        t=np.arange(20)/10
        offsets={i:np.full(2,1.-x if i<10 else -.4) for i,x in enumerate(t)}
        _,values,fit=estimate(offsets,t,range(10),range(10,20))
        self.assertEqual(len(values),10)
        self.assertAlmostEqual(values[0],1.4)
        self.assertIsNone(fit)
