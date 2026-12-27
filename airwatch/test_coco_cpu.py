import unittest

import numpy as np

from .coco_compare import choose,difference
from .coco_cpu import prepare,select


class DetectionTests(unittest.TestCase):
    def test_preprocess(self):
        img = np.zeros((28,31,3),np.uint8)
        img[:,:,2] = 255
        rgb = prepare(img,False)
        self.assertEqual(rgb.shape,(1,3,320,320))
        np.testing.assert_allclose(rgb[0,:,0,0],[1,-1,-1])
        gray = prepare(img,True)
        np.testing.assert_array_equal(gray[0,0],gray[0,2])
        self.assertEqual(rgb.dtype,np.float32)
        self.assertTrue(rgb.flags.c_contiguous)

    def test_suppression_and_fallback(self):
        boxes = np.array([[0,0,20,20],[1,1,21,21],[200,200,210,210]])
        result = select(boxes,np.array([.5,.35,.05]),640,480)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['box'],[0.,0.,40.,30.])
        self.assertEqual(choose(result,.5,[]),result)
        self.assertEqual(choose(result,.51,[1,2]),[1])
        self.assertEqual(choose([],.51,[]),[])

    def test_compare_thresholds(self):
        x = dict(box=[10,20,30,40],score=.499)
        y = dict(box=[10,20,31,40],score=.501)
        self.assertEqual(difference([x],[y])[1:],(1.,1))
        with self.assertRaises(ValueError):
            difference([x],[])
