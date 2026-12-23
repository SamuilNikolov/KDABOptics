import unittest
from unittest.mock import Mock

import numpy as np

from .mount_motion import BORDER,HEIGHT,SENSOR,WIDTH
from .row_flow import MID,SPAN,RowFlow,robust_line,warp


class FlowTests(unittest.TestCase):
    def test_outlier_resistance(self):
        y = np.linspace(-.48,.48,100)
        xy = [5,-3]+y[:,None]*[6,1]
        xy[::5] += 23
        a,b,n = robust_line(y,xy)
        np.testing.assert_allclose(a,[5,-3])
        np.testing.assert_allclose(b,[6,1])
        self.assertEqual(n,80)
        self.assertIsNone(robust_line(y[:9],xy[:9]))
        self.assertIsNone(robust_line(y*0,xy))

    def test_coverage_guard(self):
        with self.assertRaises(ValueError):
            warp([14,3],[5,0])
        for y in (0,MID,HEIGHT-1):
            expected = [5,7+y]+np.array([6,-4])*(y-MID)/SPAN+BORDER
            np.testing.assert_allclose(warp([5,7],[6,-4])@[0,y,1],expected)

    def test_first_interval_is_causal_and_fixed(self):
        flow = RowFlow(24)
        sensor = np.zeros((SENSOR[1],SENSOR[0],3),dtype=np.uint8)
        flow.observe = Mock(side_effect=[((x,0),1,True) for x in (0,5,8)])
        self.assertEqual(flow.correct(sensor,0)[2],[0,0])
        for t in (.03,.06):
            view,_,slope,_,_ = flow.correct(sensor,t)
            np.testing.assert_allclose(slope,[4,0])
            self.assertEqual(view.shape,(HEIGHT,WIDTH,3))
        with self.assertRaises(ValueError):
            flow.correct(sensor,.06)
