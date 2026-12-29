import unittest

import numpy as np

from .age_envelope import CAMERA,CAP,NOISE,bounds
from .rolling_evidence import N
from .share_range import RANGES,fractions,limits


class ShareRangeTests(unittest.TestCase):
    def test_known_and_unbounded(self):
        p=np.zeros((1,N))
        q=np.full_like(p,.25)
        lo,hi,_=limits(p,q,'known50')
        self.assertAlmostEqual(lo[0,0],.33)
        self.assertAlmostEqual(hi[0,0],.67)
        q[0,1:4]=np.nan,-.11,1.
        self.assertTrue(limits(p,q,'known50')[2][0,3])
        for rule,old in [('unknown','share100'),('max50','share50')]:
            for a,b in zip(limits(p,q,rule),bounds(p,q,old),strict=True):
                np.testing.assert_array_equal(a,b)

    def test_feasible_and_tight(self):
        rng=np.random.default_rng(488)
        b=rng.random((25,N))
        h=rng.uniform(0.,CAP,b.shape)
        p=b+rng.uniform(-NOISE,NOISE,b.shape)
        for rule,(L,U) in RANGES.items():
            q=b+(1.-rng.uniform(L,U,b.shape))*h+rng.uniform(-NOISE,NOISE,b.shape)
            low,high,c=limits(p,q,rule)
            self.assertFalse(c.any())
            self.assertTrue((low<=b+h-CAMERA).all())
            self.assertTrue((high>=b+h+CAMERA).all())
            for value,direction in [(low+CAMERA,-1),(high-CAMERA,1)]:
                for step in (0.,1.e-6):
                    age=value+direction*step
                    start=np.maximum(age-CAP,p-NOISE)
                    end=np.minimum(age,p+NOISE)
                    possible=((start<=end+1.e-11)&
                              (age-L*(age-end)>=q-NOISE-1.e-11)&
                              (age-U*(age-start)<=q+NOISE+1.e-11))
                    self.assertTrue((possible==(step==0.)).all())

    def test_switch_and_invalid(self):
        a=fractions()
        np.testing.assert_array_equal(a['release'][6:],[.5,.5,.5,0.,0.,0.,0.])
        np.testing.assert_array_equal(a['release']+a['join'],a['share50'])
        z=np.zeros((1,N))
        with self.assertRaises(ValueError):
            limits(z,z[0],'unknown')


if __name__=='__main__':
    unittest.main()
