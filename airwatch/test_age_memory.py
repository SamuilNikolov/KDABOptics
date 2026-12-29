import unittest
import numpy as np

from .age_memory import POLICIES,filter_age
from .rolling_evidence import N
from .share_range import RANGES,limits


class AgeMemoryTests(unittest.TestCase):
    def test_all_single_bounds(self):
        rng=np.random.default_rng(491)
        p=rng.uniform(0.,.8,(50,N))
        q=p+rng.uniform(-.4,1.8,p.shape)
        q[:,3]=np.nan
        seen=np.ones(p.shape,bool)
        for rule in RANGES:
            expected=limits(p,q,rule)
            w=filter_age(p,q,seen,rule,'single')
            np.testing.assert_allclose(w.lo,expected[0],atol=1.e-10)
            np.testing.assert_allclose(w.hi,expected[1],atol=1.e-10)
            np.testing.assert_array_equal(w.reset,expected[2])

    def test_change_lost_and_expiry(self):
        p=np.ones((1,N))
        q=np.full_like(p,np.nan)
        q[0,:4]=[1.,1.,1.5,1.6]
        kept=np.ones_like(p,bool)
        kept[0,3]=False
        w=filter_age(p,q,kept,'known50','bridge3')
        np.testing.assert_array_equal(w.status[0,:7],[0,0,0,3,1,1,2])
        np.testing.assert_array_equal(w.reset[0,:4],[0,0,1,0])
        np.testing.assert_array_equal(w.n[0,:8],[1,2,1,1,1,1,1,0])
        self.assertTrue(np.isnan(w.lo[0,3]))
        self.assertAlmostEqual(w.lo[0,4],1.73)
        self.assertAlmostEqual(w.hi[0,4],2.27)
        q[0,4]=3.
        w=filter_age(p,q,kept,'known50','bridge3')
        np.testing.assert_array_equal(w.status[0,4:6],[4,2])

    def test_feasibility_and_causality(self):
        rng=np.random.default_rng(15)
        p=rng.uniform(0.,.8,(32,N))
        h=rng.random((32,1))*1.4
        x=p+rng.uniform(-.05,.05,p.shape)
        q=p+.5*h+rng.uniform(-.05,.05,p.shape)
        k=rng.random(p.shape)>=.2
        for policy in POLICIES:
            w=filter_age(x,q,k,'known50',policy)
            use=w.status<=1
            self.assertTrue((w.lo[use]<=(p+h)[use]-.02).all())
            self.assertTrue((w.hi[use]>=(p+h)[use]+.02).all())
            self.assertFalse(w.reset.any())
            other=np.where((np.arange(N)>6)|~k,q+9.,q)
            z=filter_age(x,other,k,'known50',policy)
            np.testing.assert_array_equal(w.lo[:,:7],z.lo[:,:7])
            np.testing.assert_array_equal(w.hi[:,:7],z.hi[:,:7])
            np.testing.assert_array_equal(w.n[:,:7],z.n[:,:7])


if __name__=='__main__':
    unittest.main()
