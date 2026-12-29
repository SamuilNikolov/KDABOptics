import unittest
import numpy as np

from .independent_votes import apply
from .screen_vote import SHIFTS


class IndependentVoteTests(unittest.TestCase):
    def test_coverage_is_not_a_vote(self):
        k=SHIFTS.index(0)
        obs=np.full((1,13,2),np.nan)
        obs[0,[6,8]]=[21.,23.]
        seen=np.ones((1,13),bool)
        strict=apply(obs,np.isfinite(obs[...,0]),'pair3')
        covered=apply(obs,seen,'pair3')
        self.assertEqual(strict[k,1,0,4],3)
        self.assertEqual(covered[k,1,0,4],1)
        self.assertEqual(covered[k,1,0,3],3)
        self.assertEqual(covered[k,1,0,5],3)
        self.assertEqual(apply(obs,seen,'pad2')[k,1,0,4],2)
        seen[:,6]=False
        with self.assertRaises(ValueError):
            apply(obs,seen,'pair3')

    def test_before_change_and_after_loss(self):
        x=np.full((2,13,2),np.nan)
        x[0]=[0.,2.]
        seen=np.ones((2,13),bool)
        out=apply(x,seen,'pair4')
        self.assertTrue((out[:,1,0,1]==0).all())
        self.assertTrue((out[:,:,1]==3).all())
        self.assertEqual(out[SHIFTS.index(25),1,0,2],2)
        self.assertEqual(out[SHIFTS.index(25),1,0,3],1)


if __name__=='__main__':
    unittest.main()
