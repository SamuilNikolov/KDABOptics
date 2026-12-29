import unittest

import numpy as np

from .freshness_anchor import clocks,hidden
from .freshness_summary import metrics
from .check_freshness_anchor import check


class TestFreshness(unittest.TestCase):
    def test_late_trajectory_moves_without_changing_the_tag(self):
        t=np.arange(20,dtype=float).reshape(2,10)
        def point(x):
            return np.column_stack([x**2,10*x,x*0])
        actual=hidden(point,t,np.array([1.,0.,0.]),500)
        np.testing.assert_array_equal(actual[:,:5],0)
        np.testing.assert_allclose(actual[:,5:],.25-t[:,5:])
        np.testing.assert_array_equal(hidden(point,t,np.array([0.,1.,0.]),0),0)

    def test_one_sided_interval(self):
        bounds=clocks(-.3,.4)
        self.assertAlmostEqual(bounds['paired'][0],.03)
        self.assertAlmostEqual(bounds['reserve'][0],.03)
        self.assertAlmostEqual(bounds['reserve'][1],1.17)

    def test_calls(self):
        self.assertEqual(metrics(-21,-20)['behind'],1)
        self.assertEqual(metrics(-20,19)['unresolved'],1)
        self.assertEqual(metrics(-48,-45)['wrong_plus25'],1)
        self.assertEqual(metrics(60,62)['wrong_minus40'],1)
        self.assertEqual(metrics(19,19.999)['inside'],1)
        with self.assertRaises(ValueError):
            metrics(0,-2)

    def test_release(self):
        self.assertEqual(check(),480)
