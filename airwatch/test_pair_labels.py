import unittest

import numpy as np

from .pair_labels import project, veto
from .test_pixel_pair import FakeLens, detection


class LabelTests(unittest.TestCase):
    def test_veto_only(self):
        self.assertIsNone(veto(None,35.,36.,'upper'))
        self.assertIsNone(veto('DA42',35.,36.,'upper'))
        self.assertEqual(veto('DA62',14.,35.,'upper'),'DA62')
        self.assertEqual(veto('B739',35.,36.,'upper'),'B739')
        self.assertIsNone(veto('B739',14.,14.,'strict'))
        self.assertIsNone(veto('A320neo',np.nan,0.,'upper'))

    def test_measured_width(self):
        p=detection([100.,0.,0.],width=20.)
        left=FakeLens([0,0,0]),[(1.,p)],{}
        right=FakeLens([0,10,0]),[(1.,p)],{}
        points,widths=project(left,right)
        self.assertEqual(points,[(p,p)])
        np.testing.assert_allclose(widths[0],[10.,np.hypot(100.,10.)*.1])
        self.assertEqual(project(left,(right[0],[],{})),([],[]))
