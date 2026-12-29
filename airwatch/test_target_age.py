import unittest

import numpy as np

from .target_age import DRAWS,measure,schedules,simulate


class TargetAgeTests(unittest.TestCase):
    def test_hidden_age(self):
        x=np.zeros((161,2,3))
        x[:,0,0]=np.arange(161)*5.
        x[:,1,0]=50.
        z=np.zeros((DRAWS,4))
        y,d=simulate(x,z+.5,z,np.zeros((*z.shape,2)),'tied_forward')
        seen=np.ones_like(z,bool)
        common=np.full(DRAWS,5.)
        state=np.broadcast_to(x[:,0,:2],(DRAWS,161,2))
        a,s=measure(state,y,seen,common,z)
        b,t=measure(state,y,seen,common,z+.5)
        np.testing.assert_allclose(a,0.)
        np.testing.assert_allclose(b,d)
        self.assertTrue(((s==0)&(t==0)).all())

    def test_masks(self):
        common=np.array([5.,np.nan])
        adj=np.array([[0.,0.,np.nan,1.1],[0.,0.,0.,0.]])
        seen=np.ones((2,4),bool)
        seen[0,1]=False
        x,s=measure(np.zeros((2,161,2)),np.zeros((2,4,2)),seen,common,adj)
        np.testing.assert_array_equal(s,[[0,1,3,4],[2,2,2,2]])
        self.assertTrue(np.isnan(x[s!=0]).all())

    def test_paired_timing(self):
        data=schedules(11)
        for extra,reading in data.values():
            np.testing.assert_allclose(reading-extra,data['same'][1],atol=1.e-12)
        self.assertTrue((data['pulse'][0][:,1:]==0.).all())


if __name__=='__main__':
    unittest.main()
