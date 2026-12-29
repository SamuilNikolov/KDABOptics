import unittest
import numpy as np

from .lag_motion import TICKS,ZERO
from .lag_pool import estimate,pool


class LagPoolTests(unittest.TestCase):
    def setUp(self):
        self.groups={i:[i*2,i*2+1] for i in range(5)}
        self.clean={i:np.array([ZERO+5,ZERO+3]) for i in range(2,10)}
        self.changed={i:np.array([ZERO-7,ZERO-5]) for i in range(2,10)}

    def test_target_excluded_and_contamination(self):
        for k in range(4):
            x=pool(0,self.groups,self.clean,self.changed,'one_'+str(k))
            self.assertTrue(all(i>1 for ids in x.donor_ids for i in ids))
            np.testing.assert_array_equal(x.ticks,[5,3])
        np.testing.assert_array_equal(pool(0,self.groups,self.clean,self.changed,'all_changed').ticks,[-7,-5])

    def test_minimum_support_and_extreme_time(self):
        self.clean[2][:]=-1
        self.clean[3][:]=-1
        self.clean[4][1]=-1
        self.clean[5][1]=-1
        x=pool(0,self.groups,self.clean,{},'median')
        np.testing.assert_array_equal(x.status,[0,1])
        for v in self.clean.values():
            v[:]=len(TICKS)-1
        x=pool(0,self.groups,self.clean,{},'clock_100')
        np.testing.assert_array_equal(x.status,[2,2])
        self.groups[0][0]=2
        with self.assertRaises(ValueError):
            pool(0,self.groups,self.clean,{},'mean')

    def test_fractional_interpolation_and_missing(self):
        x=pool(0,self.groups,self.clean,{},'clock_250')
        state=np.broadcast_to(np.arange(161)[None,:,None],(2,161,2))
        radio=state[:,[100,110,120,130]]
        m=np.ones((2,4),bool)
        m[1]=False
        out,s=estimate(state,radio,m,x)
        np.testing.assert_array_equal(s,[0,3])
        np.testing.assert_allclose(out[0],[7.5,7.5])
        self.assertTrue(np.isnan(out[1]).all())


if __name__=='__main__':
    unittest.main()
