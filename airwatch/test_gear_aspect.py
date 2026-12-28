import unittest

import numpy as np

from .gear_aspect import aspect_range, straight_fit
from .gear_trials import camera, study


class AspectTests(unittest.TestCase):
    def setUp(self):
        self.spec=dict(offset=240.,track=7.59,wheelbase=12.64)
        self.t=np.linspace(0.,20.,21)
        self.x=2100.-70.*self.t
        self.f=np.linspace(23500.,32000.,len(self.t))

    def test_varying_focal_and_crop(self):
        for yaw in [-2.,0.,1.5]:
            uv=camera(self.x,240.,0.,np.deg2rad(yaw),self.f)+1100.+self.t
            fit=aspect_range(*uv,aspect_bias_deg=yaw,**self.spec)
            self.assertTrue(fit.valid.all())
            np.testing.assert_allclose(fit.forward_m,self.x,atol=1.e-6)
            np.testing.assert_allclose(fit.effective_f_px,self.f)
            np.testing.assert_allclose(straight_fit(self.t,fit),[70.,2100.,0.],atol=1.e-6)

    def test_outside(self):
        g=aspect_range([0.,1.,3.,0.],[1.,1.,0.,2.],[10.,1.,0.,np.nan],**self.spec)
        self.assertFalse(g.valid.any())
        self.assertTrue(np.isnan(g.forward_m).all())
        with self.assertRaises(ValueError):
            straight_fit(np.arange(4),g)
        with self.assertRaises(ValueError):
            aspect_range(0.,1.,.3,aspect_bias_deg=-5.,**self.spec)

    def test_paired_study(self):
        rows=list(study(n=16))
        self.assertEqual(len(rows),15)
        self.assertTrue(all(r['scored']==16 for r in rows))
        self.assertEqual(rows[0]['median_range_m'],rows[3]['median_range_m'])
        self.assertLess(rows[5]['median_speed_kt'],rows[4]['median_speed_kt'])
