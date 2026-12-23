import unittest

import numpy as np

from .adaptive_contrast import N,POST,LONG,WIDE,METHODS,relative_deviance,predict,screen
from .block_contrast import decide


class AdaptiveTests(unittest.TestCase):
    def test_matches_dense_restricted_likelihood(self):
        rng = np.random.default_rng(482)
        for n in (N,LONG):
            t = np.cumsum(rng.uniform(.18,.22,n))
            p = rng.normal(size=(n,3))*4.
            x = np.column_stack((np.ones(n),t,t*t,t>=t[-POST]))
            dense = []
            for sigma,rho in WIDE:
                cov = sigma**2*rho**(abs(t[:,None]-t[None,:])/.2)
                u = np.linalg.solve(cov,x)
                gram = x.T@u
                e = p-x@np.linalg.solve(gram,u.T@p)
                dense.append(np.sum(e*np.linalg.solve(cov,e))+
                             3.*(np.linalg.slogdet(cov)[1]+np.linalg.slogdet(gram)[1]))
            actual = relative_deviance(t[None],p[None])[0]
            np.testing.assert_allclose(actual,dense-np.min(dense),atol=1.e-7)
            moved = p+x@rng.normal(size=(4,3))*100.
            np.testing.assert_allclose(relative_deviance(t[None],moved[None])[0],actual,atol=1.e-7)

    def test_reference_and_future_invariance(self):
        rng = np.random.default_rng(304)
        t = np.arange(95)*.2
        r = np.tile([0.,1.,0.],(len(t),1))
        p = 1500.*r+rng.normal(size=(12,len(t),3))*2.
        p[:,17:42,0] += 19.
        p[:,60:,2] -= 19.
        base = decide(t,r,p)[2]
        out = predict(t,r,p)[2]
        self.assertTrue((out['best14']&~base['robust45']).any())
        np.testing.assert_array_equal(base['robust45'],out['robust45'])
        np.testing.assert_array_equal(base['robust5'],out['robust5'])
        for m in METHODS:
            self.assertFalse((out[m]&~base['robust45']&~base['timed']).any())
        for a,b in [('cautious14','plausible14'),('plausible14','best14'),('strict30','dual30'),
                    ('dual30','plausible14'),('dual30','plausible30'),('robust5','strict5'),
                    ('strict5','dual5'),('dual5','dual30')]:
            self.assertFalse((out[a]&~out[b]).any())
        for stop in (22,24,29,30,31,48,67,95):
            actual = predict(t[:stop],r[:stop],p[:,:stop])[2]
            for k in METHODS:
                np.testing.assert_array_equal(actual[k],out[k][:,:stop])

    def test_short_history(self):
        t = np.arange(N)[None,:]*.2
        p = np.zeros((1,N,3))
        result = screen(t,p,np.array([3.]),np.array([20.]))
        self.assertNotIn('dual30',result)
        self.assertIn('best14',result)
        with self.assertRaises(ValueError):
            relative_deviance(-t,p)
