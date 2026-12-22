"""Integer sensor sampling must preserve linear interpolation exactly."""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from .infer import search_image
from .uhd_decimation import pair,summary


class DecimationTests(unittest.TestCase):
    def test_exact_centers_and_padded_rows(self):
        rng = np.random.default_rng(41)
        image = rng.integers(0,256,(2160,3844,3),'u1')[:,2:-2]
        self.assertFalse(image.flags.c_contiguous)
        for plane in (image,cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)):
            small = search_image(plane,1/3)
            np.testing.assert_array_equal(small,plane[1::3,1::3])
            np.testing.assert_array_equal(small,cv2.resize(plane,None,fx=1/3,fy=1/3))
        first,a = pair(image,0)
        second,b = pair(image,1)
        np.testing.assert_array_equal(a,b)
        self.assertEqual((first['first'],second['first']),('linear','exact'))
        self.assertEqual(len(list(summary([first,second]))),6)

    def test_other_ratios_keep_filter(self):
        rng = np.random.default_rng(33)
        frame = rng.integers(0,256,(108,192,3),'u1')
        self.assertIs(search_image(frame,1.),frame)
        for scale in (.5,2/3,1/3):
            np.testing.assert_array_equal(search_image(frame,scale),
                                          cv2.resize(frame,None,fx=scale,fy=scale))

    def test_reject_different_output(self):
        with patch('airwatch.uhd_decimation.search_image',return_value=np.ones((720,1280,3),'u1')):
            with self.assertRaisesRegex(ValueError,'mismatch'):
                pair(np.zeros((2160,3840,3),'u1'),1)

    def test_order_and_duration(self):
        a = dict(frame=0,first='linear',linear_ms=5,exact_ms=1,linear_thread_ms=3,exact_thread_ms=1)
        b = dict(a,frame=1,first='exact',linear_ms=4,exact_ms=6)
        s = list(summary([a,b]))
        self.assertEqual((s[0]['saved_ms50'],s[0]['faster']),(1.,1))
        for bad in ([],[a],[b,a],[a,dict(b,first='linear')],[a,dict(b,exact_ms=float('nan'))]):
            with self.assertRaises(ValueError):
                list(summary(bad))
