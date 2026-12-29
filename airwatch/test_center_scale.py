import unittest

import cv2
import numpy as np

from .center_scale import CenterScale,matrix,normalize


class CenteredCalibration(unittest.TestCase):
    def setUp(self):
        noise=np.random.default_rng(4147).integers(0,256,(480,800),dtype=np.uint8)
        self.texture=cv2.GaussianBlur(noise,(5,5),1.2)
        self.center=(399.5,239.5)
        self.solver=CenterScale(self.texture,self.center)

    def test_new_scales_out_of_order_with_occlusion(self):
        for scale in (1.13671,.9123,1.,1.28691,1.00975):
            im=cv2.warpPerspective(self.texture,matrix(self.center,scale),(800,480))
            im[80:260,300:570]=68
            fit=self.solver.measure(im)
            self.assertEqual(fit.status,'ok')
            self.assertLess(abs(fit.scale-scale),.00075)
            self.assertGreaterEqual(fit.consistent,6)

    def test_withhold_no_signal(self):
        blank=np.zeros_like(self.texture)
        self.assertEqual(CenterScale(blank,self.center).measure(self.texture).status,'texture')
        self.assertIsNone(self.solver.measure(blank).scale)
        self.assertIsNone(self.solver.measure(self.texture[::-1].copy()).scale)
        self.assertTrue(np.isfinite(normalize(np.zeros((2,2)))).all())

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            self.solver.measure(self.texture[:100])
        with self.assertRaises(ValueError):
            CenterScale(self.texture,(400,25))
        with self.assertRaises(ValueError):
            matrix(self.center,float('nan'))
