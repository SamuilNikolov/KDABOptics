import unittest

import numpy as np

from .cue_direction import corrections


class CueDirectionTests(unittest.TestCase):
    def test_sign_and_limits(self):
        x=np.zeros((4,3))
        learned=np.array([[6.,8.,0.],[4.,0.,0.],[-3.,0.,0.],[0.,0.,.2]])
        center=np.array([[1.2,0,0],[-1.,0,0],[-6.,0,0],[0.,0.,0.]])
        out,a,b,same=corrections(x,learned,center,[1.,0,0])
        np.testing.assert_array_equal(same,[True,False,True,False])
        np.testing.assert_allclose(out['agree'][0],[2.4,3.2,0.])
        np.testing.assert_allclose(out['minimum'][0],[1.2,1.6,0.])
        np.testing.assert_allclose(out['axis'][0],[1.2,0.,0.])
        np.testing.assert_allclose(out['axis'][1:],[[0.,0.,0.],[-3.,0.,0.],[0.,0.,0.]])
        np.testing.assert_allclose(a,[2.4,4.,-3.,0.])
        np.testing.assert_allclose(b,center[:,0])

    def test_invariance(self):
        rng=np.random.default_rng(451)
        base=rng.normal(0.,1.,(300,3))
        learned=base+rng.normal(0.,5.,base.shape)
        center=base+rng.normal(0.,3.,base.shape)
        u=np.array([.6,.8,0.])
        outputs,a,b,same=corrections(base,learned,center,u)
        negative=corrections(base,learned,center,-u)[0]
        for rule,value in outputs.items():
            np.testing.assert_allclose(value,negative[rule])
            if rule in ('minimum','axis','agree'):
                self.assertTrue((np.linalg.norm(value-base,axis=1)<=4.00000001).all())
                np.testing.assert_allclose(value[~same],base[~same])
            if rule in ('minimum','axis'):
                self.assertTrue((np.abs((value-base)@u)<=np.minimum(abs(a),abs(b))+1.e-8).all())

    def test_empty_and_bad(self):
        x=np.empty((0,3))
        self.assertEqual(corrections(x,x,x,[1,0,0])[0]['agree'].shape,(0,3))
        with self.assertRaises(ValueError):
            corrections(x,x,x,[3,0,0])
        with self.assertRaises(ValueError):
            corrections(x,x,np.empty((1,3)),[1,0,0])
