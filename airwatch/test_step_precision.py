import unittest

import numpy as np

from . import step_precision as step


class StepPrecisionTests(unittest.TestCase):
    def test_recover_clean_step(self):
        t = np.arange(18)[None,:]*.2+1.
        u = np.zeros((1,18,3))
        u[...,1] = 1.
        p = 1000.*u
        p[:,13:] += [15.,-25.,-12.]
        result,split = step.estimate(t,u,p)
        self.assertEqual(split[0],t[0,13])
        self.assertEqual(tuple(result),step.METHODS)
        for r in result.values():
            np.testing.assert_allclose(r[0],[15.,-12.],atol=1.e-8)

    def test_minimum_under_assumed_covariance(self):
        rng = np.random.default_rng(18)
        t = np.arange(18)[None,:]*.2+rng.uniform(-.03,.03,(8,18))
        split = t[np.arange(8),np.arange(8,16)]
        s = (t>=split[:,None]).astype(float)
        weights = step.weights(t,split)
        c = step.covariance(t,s)
        for name,w in weights.items():
            np.testing.assert_allclose(np.sum(s*w,axis=1),1.)
            if name in c:
                def v(a):
                    return np.einsum('bi,bij,bj->b',a,c[name],a)
                for other in weights.values():
                    self.assertTrue(np.all(v(w)<=v(other)+1.e-8))
        with self.assertRaises(ValueError):
            step.weights(t,t[:,0])
        with self.assertRaises(ValueError):
            step.weights(t,t[:,8]+.05)
