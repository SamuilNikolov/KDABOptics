import unittest

import cv2
import numpy as np

from .axial_search import MODES,axial,order,scales
from .rear_contrast import search
from .rear_match import SPANS,template


class AxialTests(unittest.TestCase):
    def test_order(self):
        self.assertEqual(list(map(lambda m:len(scales(m)),MODES)),[17,9,5,5])
        for i in range(4):
            self.assertEqual(set(order(k)[i] for k in range(4)),set(MODES))
        with self.assertRaises(ValueError):
            scales('test')

    def test_agreement_and_distinct_scales(self):
        image=np.full((240,300),128,np.uint8)
        for x in (90,165):
            cv2.circle(image,(x,80),6,10,-1)
        cv2.circle(image,(127,70),9,30,-1)
        reference=template(image,(90,80,165,80))
        baseline=search(image,reference)['axial']
        hit,grid=axial(image,reference,'full')
        self.assertEqual(baseline,hit)
        self.assertEqual(len(grid),len(SPANS))
        coarse,_=axial(image,reference,'coarse')
        fine,grid=axial(image,reference,'refine')
        self.assertEqual(len(set(grid)),len(grid))
        self.assertGreaterEqual(fine.score,coarse.score)
        self.assertGreaterEqual(baseline.score,fine.score)
