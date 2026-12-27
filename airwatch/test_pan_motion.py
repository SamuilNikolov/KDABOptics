import unittest

import cv2
import numpy as np

from .pan_motion import PanMotion,align,proposals,residual


class PanTests(unittest.TestCase):
    def test_uniform(self):
        a = np.zeros((180,320),np.uint8)
        self.assertIsNone(align(a,a))
        self.assertFalse(proposals(a,1.))

    def test_pan_and_motion(self):
        rng = np.random.default_rng(984)
        src = rng.integers(65,145,size=(240,320),dtype=np.uint8)
        a = cv2.GaussianBlur(src,(3,3),.8)
        b = cv2.warpAffine(a,np.float32([[1,0,4],[0,1,2]]),(320,240))
        matrix = align(a,b)
        self.assertIsNotNone(matrix)
        np.testing.assert_allclose(matrix[:,2],[-4.,-2.],atol=.5)
        self.assertFalse(proposals(residual(b,a,matrix),1.))
        for level in (0,255):
            change = b.copy()
            change[65:71,140:171] = level
            rows = proposals(residual(change,a,matrix),1.)
            self.assertEqual(len(rows),1)
            np.testing.assert_allclose(rows[0]['center_px'],[155.,68.],atol=1.)
            self.assertIsNone(rows[0]['model'])

    def test_discontinuity(self):
        reader = PanMotion()
        for t,shape in ((0.,80),(.1,80),(.2,80),(1.,80),(.1,80),(.2,100)):
            blank = np.zeros((shape,120,3),np.uint8)
            self.assertEqual(reader.step(dict(time_s=t),blank),[])
        self.assertEqual(reader.epochs,4)
        with self.assertRaises(ValueError):
            reader.step(dict(time_s=float('nan')),blank)
