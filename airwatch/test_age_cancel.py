import unittest
import numpy as np

from . import age_cancel_trials as study
from . import age_cancel_results as results
from .age_cancel_geometry import residuals


class CancellationTests(unittest.TestCase):
    def test_paired_release_geometry(self):
        v = np.array([[30.,40.,0.],[30.,40.,0.]])
        ref = dict(pulse=np.arange(2),point=v,velocity=v,axis=v/50.)
        old = dict(ref,point=.1*v)
        p,d = residuals(ref,old,[1],45.,1)
        np.testing.assert_allclose([p,d],0.,atol=1.e-10)
        np.testing.assert_allclose(residuals(ref,old,[1],45.,-1)[0],[90.])
        with self.assertRaises(ValueError):
            residuals(ref,dict(old,pulse=np.arange(2)+1),[1],45.,1)

    def test_exact_constant_velocity_cancellation(self):
        v = np.array([30.,40.,0.])
        def pos(t):
            return np.outer(t,v)
        at = 7.
        size = study.amount(pos,at)
        self.assertAlmostEqual(size,45.)
        t = np.arange(10.)
        np.testing.assert_allclose(pos(t-.90)+size*v/50.,pos(t),atol=1.e-10)
        with self.assertRaises(ValueError):
            study.amount(lambda t:np.zeros((2,3)),at)
        self.assertEqual(len(set(study.CASES)),9)

    def test_first_issue_and_control(self):
        ns = np.ones(6,int)
        labels = dict(current=np.array([0.,30.,-30.,0.,30.,0.]),
                      verified=np.ones(6,bool),lag=np.zeros(6))
        idx = np.array([0,1,2,4,5])
        d = np.array([11.,20.,-20.,28.,-17.])
        v = results.score(ns,labels,idx,idx,d,d)
        np.testing.assert_equal(v['supported'],[[False,False],[True,False]])
        np.testing.assert_equal(v['within5'],[[False,False],[True,False]])
        np.testing.assert_equal(v['early'],[[False,False],[False,True]])
        with self.assertRaises(ValueError):
            results.score(ns,labels,idx*0,idx,d,d)

    def test_wrong_sign_and_excess(self):
        d = np.array([31.,28.])
        labels = dict(current=np.array([0.,30.,-30.]),
                      verified=np.ones(3,bool),lag=np.zeros(3))
        idx = np.array([1,2])
        stats = results.score(np.ones(3,int),labels,idx,idx,d,d)
        np.testing.assert_equal(stats['correct'],[[True,False]])
        np.testing.assert_equal(stats['opposite'],[[False,True]])
        np.testing.assert_equal(stats['excessive'],[[True,True]])
