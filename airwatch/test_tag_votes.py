import unittest

import numpy as np

from .tag_votes import votes


class VoteTests(unittest.TestCase):
    def run_case(self,values,ns=None,reset=None,skip=None):
        x = np.array(values,float)
        rows = np.zeros((len(x),3))
        rows[:,0] = 1.
        rows[:,2] = np.arange(len(x))
        if reset is not None:
            rows[reset,1] = 1.
        if skip is not None:
            rows[skip:,2] += 2.
        return votes(x,rows,np.array(ns or [len(x)]))

    def test_direction_and_current_limit(self):
        a = self.run_case([15.,30.,18.,-22.,0.,-30.,-16.,-24.])
        np.testing.assert_equal(a['two'],[0,15,18,0,0,0,-16,-16])
        np.testing.assert_equal(a['three'],[0,0,15,0,0,0,0,-16])
        np.testing.assert_equal(a['two_of_three'],[0,15,18,0,0,-22,-16,-24])
        for v in a.values():
            self.assertTrue((abs(v)<=abs(a['single'])).all())

    def test_boundaries_and_causality(self):
        for kw in (dict(ns=[2,0,3]),dict(reset=2),dict(skip=2)):
            a = self.run_case([20.]*5,**kw)
            self.assertEqual(a['two_of_three'][2],0.)
            self.assertEqual(a['three'][3],0.)
            self.assertEqual(a['three'][4],20.)
        first = self.run_case([21.,31.,42.])
        extended = self.run_case([21.,31.,42.,-29.])
        for name,v in first.items():
            np.testing.assert_equal(v,extended[name][:3])

    def test_lost_link_and_bad_data(self):
        rows = np.array([[1.,0.,0.],[0.,0.,1.],[1.,0.,2.]])
        out = votes(np.array([15.,0.,17.]),rows,np.array([3]))
        self.assertEqual(out['two_of_three'][-1],0.)
        with self.assertRaises(ValueError):
            votes(np.array([15.,18.,17.]),rows,np.array([3]))
        with self.assertRaises(ValueError):
            self.run_case([1.,np.nan])
