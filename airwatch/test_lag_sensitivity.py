import unittest

import numpy as np

from . import lag_report as report,lag_sensitivity as timing
from .test_noise_fit import sample


class LagTests(unittest.TestCase):
    def test_sign_and_units(self):
        v = np.array([[70.,-5.],[-18.,0.]])
        delta = np.array([[25.,12.],[-13.,16.]])
        observed = delta-.2*v
        np.testing.assert_allclose(timing.adjust(observed,v,200),delta)
        np.testing.assert_allclose(timing.adjust(observed[0],v[0],-100),delta[0]-.3*v[0])
        for h in (400,float('nan'),True):
            with self.assertRaises(ValueError):
                timing.adjust(observed,v,h)

    def test_stationary_and_bank(self):
        t,u,p,_ = sample()
        v,_,_ = timing.estimate(t,u,p,t+.01)
        self.assertEqual(tuple(v),timing.METHODS)
        for h in timing.DELAYS:
            self.assertEqual(len(report.assumptions(h)),8)
            for k in report.assumptions(h):
                np.testing.assert_allclose(v[k],v[0],atol=1.e-7)

    def test_replay_accounting(self):
        old = dict.fromkeys(timing.METHODS,(7.,True))
        old[200] = (4.,True)
        releases = [(('test',200,'lateral',25),True,.8,1,old,.25),
                    (('test',200,'lateral',25),True,1.,2,dict.fromkeys(timing.METHODS,(3.,True)),None),
                    (('test',200,'lateral',25),True,None,0,dict.fromkeys(timing.METHODS,(None,False)),None)]
        rows = list(report.summarize([('circuit',releases)]))
        ref = [dict(rows[0],method='persistent')]
        self.assertEqual(report.reconcile(rows,ref),24)
        row = next(x for x in rows if x['assumed_ms']==200)
        self.assertEqual((row['gained'],row['accurate'],row['error_n']),(1,2,1))
        row['lost'] = 1
        with self.assertRaises(ValueError):
            report.reconcile(rows,ref)
