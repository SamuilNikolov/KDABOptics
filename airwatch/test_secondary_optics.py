from types import SimpleNamespace
from unittest import TestCase

import numpy as np

from .secondary_optics import projection,camera_rows,describe
from .recheck import frame_clearance


LENS = SimpleNamespace(spec={'fov':8.},model=1,k=[0]*4,w=1280,h=720,center=np.array([639.5,359.5]))


class OpticsTests(TestCase):
    def test_clearance_matches_independent_publication_rule(self):
        for pos in ([1100.,500.],[639.5,359.5],[4.,197.]):
            _,margin = projection([pos],[[140,20]],LENS,1280,1.)
            o = dict(width_px=140,height_px=20,center_px=pos)
            self.assertAlmostEqual(margin[0],frame_clearance(o,1280,720))

    def test_resolution_and_angle_have_different_effects(self):
        inputs = ([[1219.,351.]],[[110.,24.]],LENS)
        size,margin = projection(*inputs,1280,1.)
        high,border = projection(*inputs,3840,1.)
        np.testing.assert_allclose(high,3*size)
        np.testing.assert_allclose(border,margin)
        wider,room = projection(*inputs,1280,1.1)
        self.assertLess(wider[0,0],size[0,0])
        self.assertGreater(room[0],margin[0])
        grid = dict(camera_rows(*inputs))
        self.assertEqual(grid[1280,1.]['margin25'],0)
        self.assertEqual(grid[1920,1.1]['both120'],1)
        self.assertEqual(grid[1280,1.1]['both120'],0)

    def test_inconsistent_projection_fails(self):
        for size,width,factor in [([[0,10]],1280,1.),([[2,3]],-1,1.),([[1,3]],1280,.95),
                                  ([[5,1]],1280,23.),([[np.nan,1]],1280,1.)]:
            with self.assertRaises(ValueError):
                projection([[100,200]],size,LENS,width,factor)

    def test_detected_and_geometric_clearance_are_distinct(self):
        gt = dict(center=np.array([[1228.,300.],[1227.,300.]]),size=np.array([[100.,30.],[100.,30.]]),
                  distance=np.array([900.,902.]))
        o = dict(center_px=[1222.,300.],width_px=70.,height_px=25.,visual_model=None,outline_limited=True)
        data = describe([(0,1.,'abstain',None),(1,1.05,'miss',None)],'DA62',{(0,'DA62'):o},
                        [{'frame':0},{'frame':1}],gt,LENS)
        self.assertEqual(data['geometric_margin10'],0)
        self.assertEqual((data['detected_margin25'],data['outline_limited']),(1,1))
        self.assertEqual((data['median_width_ratio'],data['median_drift_px_s']),(.7,20.))
