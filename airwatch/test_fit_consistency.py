import unittest

import numpy as np

from .fit_consistency import Quality, RULES, assess


class FitTests(unittest.TestCase):
    def test_line_and_past(self):
        t=np.arange(91)/30.
        x=np.outer(t,[30.,2.,-1.])+np.array([5.,12.,20.])
        x[:30]+=100.
        q=assess(t,x,3.)
        self.assertEqual(q.used,61)
        np.testing.assert_allclose(q.state,[x[-1],[30.,2.,-1.]])
        for rule in RULES:
            self.assertEqual(q.decision(*rule),'keep')
        with self.assertRaises(ValueError):
            assess(t,x,2.9)

    def test_late_step(self):
        t=np.arange(61)/30.
        x=np.outer(t,[0.,40.,0.])
        x[t>=1.5,0]+=20.
        q=assess(t,x,2.)
        self.assertAlmostEqual(q.forecast,20.)
        self.assertEqual(q.decision('combined',10.),'inconsistent')
        self.assertEqual(q.decision('original',None),'keep')
        with self.assertRaises(ValueError):
            q.decision('scatter',7.)

    def test_sparse(self):
        t=np.r_[np.arange(40)/30.,2.]
        q=assess(t,np.outer(t,[0.,30.,0.]),2.)
        self.assertEqual(q.decision('forecast',5.),'short')
        self.assertEqual(q.decision('combined',5.),'short')
        self.assertEqual(q.decision('scatter',5.),'keep')

    def test_invalid_history(self):
        t=np.arange(61)/30.
        for bad in (t[::-1],t+1,t[42:],t[:-10]):
            with self.assertRaises(ValueError):
                assess(bad,np.outer(bad,[20.,0.,0.]),2.)

    def test_no_carry_across_recordings(self):
        from .consistency_study import gaps, masks
        x=np.array([[True,False,False],[False,False,True],[True]*3,[False]*3])
        self.assertEqual(gaps(x).tolist(),[2,2,0,3])
        q=Quality(np.zeros((2,3)),60,5.,np.nan,1.,11.)
        kept,short=masks(q)
        self.assertEqual(kept&short,0)
        for i,rule in enumerate(RULES):
            self.assertEqual(bool(kept&(1<<i)),q.decision(*rule)=='keep')
            self.assertEqual(bool(short&(1<<i)),q.decision(*rule)=='short')
