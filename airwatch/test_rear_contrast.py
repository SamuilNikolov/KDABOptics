import unittest

import cv2
import numpy as np

from .rear_contrast import contrast,search
from .rear_match import propose,template


class RearContrastTests(unittest.TestCase):
    def test_line_or_dot(self):
        background=np.full((48,60),150,np.float32)
        background[10:13]=25.
        background[:,40:43]=25.
        cv2.circle(background,(20,30),2,25.,-1)
        axial,cross,relaxed=contrast(background)
        for a in (axial,cross):
            self.assertEqual(a[11,15],0.)
            self.assertEqual(a[35,41],0.)
            self.assertGreater(a[30,20],.8)
        # Ignoring one failed direction also lets a perfect straight wire through.
        self.assertGreater(relaxed[11,15],.8)
        self.assertGreater(relaxed[35,41],.8)
        self.assertGreater(relaxed[30,20],.8)

    def test_reference_equivalence(self):
        image=np.full((120,200),128,np.uint8)
        cv2.circle(image,(50,59),2,15,-1)
        cv2.circle(image,(74,61),2,15,-1)
        cv2.circle(image,(62,57),3,40,-1)
        cv2.line(image,(46,55),(78,55),224,1)
        incoming=(50,59,74,61)
        ref=template(image,incoming)
        a=search(image,ref,[24])
        b=propose(image,ref,[24])
        # OpenCV's float32 template response can differ by a few ULPs across allocations.
        first,second=a['combined'],b['combined']
        self.assertEqual(first.coords(),second.coords())
        self.assertEqual(first.spacing,second.spacing)
        self.assertAlmostEqual(first.score,second.score,delta=1.e-6)
        np.testing.assert_allclose(a['axial'].coords(),incoming,atol=1.)
