import unittest
import numpy as np

from . import motion_noise as motion,noise_fit
from .test_noise_fit import sample


class MotionNoiseTests(unittest.TestCase):
    def test_identical_baseline_model_weights_and_rotation(self):
        t,u,p,s = sample()
        p += np.random.default_rng(21).normal(0.,2.,p.shape)
        p[...,1] += 70.*t
        cov,prior = noise_fit.distribution(t,p,s)
        v,cross,no,yes = motion.models(t,p,s,cov)
        np.testing.assert_allclose(no/no.sum(axis=1,keepdims=True),prior,atol=1.e-8)
        np.testing.assert_allclose((no+yes).sum(axis=1),1.)
        np.testing.assert_allclose(cross.sum(axis=1),1.)
        r = np.linalg.qr(np.random.default_rng(22).normal(size=(3,3)))[0]
        a,b,c,d = motion.models(t,p@r,s,cov)
        for left,right in [(a,v@r),(b,cross),(c,no),(d,yes)]:
            np.testing.assert_allclose(left,right,atol=1.e-8)

    def test_along_motion_jitter_and_step_invariance(self):
        t,u,p,s = sample()
        p[...,0] += t*75.
        c,_ = noise_fit.distribution(t,p,s)
        def weight(points):
            return motion.models(t,points,s,c)[-1].sum(axis=1)
        jittered = p.copy()
        jittered[...,0] += np.tile([5.,-5.],9)
        self.assertTrue((weight(jittered)>weight(p)).all())
        np.testing.assert_allclose(weight(jittered),weight(jittered+s[...,None]*[10.,32.,-17.]),atol=1.e-8)

    def test_static(self):
        t,u,p,_ = sample()
        values,split,ratio = motion.estimate(t,u,p,t+.03)
        self.assertEqual(tuple(values),motion.METHODS)
        np.testing.assert_allclose(split,t[:,13])
        np.testing.assert_allclose(ratio,0.)
        for v in values.values():
            np.testing.assert_allclose(v,np.tile([20.,15.],(10,1)),atol=1.e-7)
