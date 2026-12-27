import unittest

import numpy as np

from . import aid_range_trials as s
from .aid_range_results import bias
from .aid_range_links import link_counts
from .test_rebound import track


class HeldRangeTests(unittest.TestCase):
    def test_earlier_links_cannot_rescue_a_lost_shift(self):
        rows = track(30.,0.)
        meta = np.zeros((12,len(s.anchor.META)))
        meta[:,s.anchor.META.index('verified')] = 1.
        meta[6:9,s.anchor.META.index('current')] = 30.
        meta[11,s.anchor.META.index('current')] = -30.
        meta[11,s.anchor.META.index('verified')] = 0.
        v = link_counts(meta,rows,np.array([4,5,3]))
        np.testing.assert_equal(v['verified'],[[True,False]])
        np.testing.assert_equal(v['three_usable'],[[True,False]])
        np.testing.assert_equal(v['any_uncertain'],[[False,True]])

    def test_no_development_inputs_and_nonoverlapping_sizes(self):
        name = s.clips('test')[0]
        with self.assertRaises(ValueError):
            s.design('test',839123,name)
        self.assertEqual(len(set(s.CASES)),9)
        for i in range(840000,840120):
            amounts,dt,sign = s.design('test',i,name)
            self.assertTrue(10.<=amounts['small']<25.)
            self.assertTrue(25.<=amounts['middle']<65.)
            self.assertTrue(65.<=amounts['outside']<120.)
            self.assertTrue(abs(dt)<=3. and abs(sign)==1.)

    def test_magnitude_bias_does_not_cancel_opposite_sign(self):
        y = np.tile([0.,40.,-40.],10)
        first = np.arange(30)
        ok = np.ones((10,2),bool)
        self.assertEqual(bias(y*.75,first,y,ok),(-10.,0.))
        self.assertEqual(bias(y*1.25,first,y,ok),(10.,0.))
        self.assertEqual(bias(y,first,y,~ok),('',''))
        with self.assertRaises(ValueError):
            bias(y,first,y,ok[:2])

    def test_no_correction_after_skipping_an_opportunity(self):
        first = np.tile([2,0,1],10)
        y = np.array([60.,-60.])
        x = np.array([62.,-90.])
        ok = np.tile([True,False],(10,1))
        self.assertEqual(bias(x,first,y,ok),(2.,0.))
