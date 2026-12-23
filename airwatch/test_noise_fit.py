import unittest

import numpy as np

from . import noise_fit as fit


def sample():
    rng = np.random.default_rng(918)
    t = np.arange(18)[None,:]*.2+rng.uniform(-.02,.02,(10,18))
    u = np.zeros((*t.shape,3))
    u[...,1] = 1.
    step = (t>=t[:,[13]]).astype(float)
    p = 2000.*u+step[...,None]*np.array([20.,0.,15.])
    return t,u,p,step


class NoiseTests(unittest.TestCase):
    def test_dense_restricted_likelihood(self):
        t,u,p,s = sample()
        p += np.random.default_rng(914).normal(size=p.shape)*2.
        cov,prob = fit.distribution(t,p,s)
        for i in range(len(t)):
            x = np.column_stack([np.ones(18),t[i],t[i]**2,s[i]])
            q = np.linalg.qr(x,mode='complete')[0][:,4:]
            v = q.T@p[i]
            scores = []
            for a in cov[i]:
                c = q.T@a@q
                scores.append(3*np.linalg.slogdet(c)[1]+np.sum(v*np.linalg.solve(c,v)))
            raw = np.exp(-.5*(scores-np.min(scores)))
            np.testing.assert_allclose(prob[i],raw/raw.sum(),atol=1.e-9)
        # Step magnitude and constant acceleration are nuisance regressors.
        _,other = fit.distribution(t,p+np.stack([s*100.,t,t*t],axis=2),s)
        np.testing.assert_allclose(prob,other,atol=1.e-10)

    def test_preserve_step_and_time(self):
        t,u,p,_ = sample()
        result,split,prob = fit.estimate(t,u,p,t+.03)
        self.assertEqual(tuple(result),fit.METHODS)
        np.testing.assert_allclose(split,t[:,13])
        np.testing.assert_allclose(prob.sum(axis=1),1.)
        for r in result.values():
            np.testing.assert_allclose(r,np.tile([20.,15.],(10,1)),atol=1.e-7)
        for exposure in [t-.001,t+.08,t[0]]:
            with self.assertRaises(ValueError):
                fit.estimate(t,u,p,exposure)

    def test_lag_correction(self):
        t,u,_,_ = sample()
        f = t+.04
        def rays(t):
            return np.stack([np.sin(t*.02),np.cos(t*.02),np.zeros_like(t)],axis=2)
        out = fit.align(t,rays(f),f)
        np.testing.assert_allclose(out[:,1:],rays(t)[:,1:],atol=5.e-9)
        np.testing.assert_allclose(out[:,0],rays(f)[:,0])
