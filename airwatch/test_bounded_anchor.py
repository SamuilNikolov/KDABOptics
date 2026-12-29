import unittest

import numpy as np

from .bounded_anchor import LIMITS, RULES, apply
from .check_bounded_anchor import METHODS, check


class TestBound(unittest.TestCase):
    def test_limit_is_three_dimensional_and_per_point(self):
        x=np.array([[7.,5.,2.]]*3)
        change=np.array([[3.,-4.,12.],[0.,0.,0.],[0.,.3,.4]])
        for rule,limit in LIMITS.items():
            actual=apply(x,x+change,rule)
            np.testing.assert_allclose(actual[0]-x[0],change[0]*limit/13)
            np.testing.assert_allclose(actual[1:],(x+change)[1:])
            np.testing.assert_allclose(apply(x[:1],(x+change)[:1],rule),actual[:1])
        np.testing.assert_array_equal(apply(x,x+change,'anchor'),x)
        np.testing.assert_array_equal(apply(x,x+change,'offset'),x+change)
        np.testing.assert_allclose(apply(x,x+change,'half'),x+.5*change)
        for rule in RULES:
            self.assertEqual(apply(x[:0],x[:0],rule).shape,(0,3))

    def test_invalid_inputs(self):
        x=np.zeros((2,3))
        for y in [x[0],x[:1],x[:,:2],np.full_like(x,np.nan)]:
            with self.assertRaises(ValueError):
                apply(x,y,'anchor')
        with self.assertRaises(ValueError):
            apply(x,x,'unknown')

    def test_release(self):
        self.assertEqual(RULES,METHODS)
        self.assertEqual(check(),264)
