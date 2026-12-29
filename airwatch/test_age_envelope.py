import unittest
import numpy as np

from .age_envelope import CAMERA,CAP,LIMITS,NOISE,bounds,project
from .rolling_evidence import N


class AgeEnvelopeTests(unittest.TestCase):
    def test_possible_clocks_covered(self):
        rng=np.random.default_rng(486)
        shape=200,N
        b=rng.random(shape)
        h=rng.uniform(0.,CAP,shape)
        p=b+rng.uniform(-NOISE,NOISE,shape)
        for name,params in LIMITS.items():
            r,s,l=params or (0.,0.,0.)
            q=b+h*(1.-rng.uniform(0.,r,shape))+rng.uniform(-NOISE-s,NOISE+l,shape)
            lo,hi,conflict=bounds(p,q,name)
            self.assertFalse(conflict.any())
            self.assertTrue((lo<=b+h-CAMERA).all())
            self.assertTrue((hi>=b+h+CAMERA).all())

    def test_grid_search(self):
        # For each base age on a dense grid, solve the feasible hidden-age range.
        p=np.full((1,N),.4)
        t=np.array([-.2,-.11,-.1,-.05,0.,.08,.15,.3,.65,1.,1.5,1.6,1.61])
        q=p+t
        b=np.linspace(.35,.45,10001)[:,None]
        for name,params in LIMITS.items():
            if params is None:
                continue
            r,s,l=params
            lo,hi,c=bounds(p,q,name)
            hmin=np.maximum(0.,q-NOISE-l-b)
            hmax=np.full_like(hmin,CAP) if r==1. else np.minimum(CAP,(q+NOISE+s-b)/(1-r))
            ok=(hmin<=hmax+1.e-10)&(b<=q+NOISE+s+1.e-10)
            np.testing.assert_array_equal(c[0],~ok.any(0))
            for j in np.flatnonzero(~c[0]):
                self.assertAlmostEqual(lo[0,j]+CAMERA,(b+hmin)[ok[:,j],j].min(),places=4)
                self.assertAlmostEqual(hi[0,j]-CAMERA,(b+hmax)[ok[:,j],j].max(),places=4)

    def test_missing_conflict_and_full_sharing(self):
        p=np.ones((1,N))
        q=p.copy()
        q[0,:3]=[np.nan,.89,2.61]
        lo,hi,bad=bounds(p,q,'share100')
        np.testing.assert_array_equal(bad[0,:4],[False,True,True,False])
        self.assertTrue(np.isnan(lo[0,:3]).all())
        self.assertAlmostEqual(hi[0,4],2.57)
        self.assertAlmostEqual(lo[0,4],.93)
        b=project((p,p,p*10,p*0),(lo,hi,bad))
        np.testing.assert_allclose(b[0,4],[9.3,25.7])
        with self.assertRaises(ValueError):
            bounds(p,p[:,:-1],'anchor')


if __name__=='__main__':
    unittest.main()
