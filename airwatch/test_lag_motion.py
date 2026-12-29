import unittest

import numpy as np

from .lag_motion import RECEIPTS,STATUS,TICKS,TRAIN,align,evaluate


def motion(accel):
    t=np.arange(161)*.1
    p=np.stack((30*t,accel*t*t*.5),-1)
    v=np.stack((np.full_like(t,30.),accel*t),-1)
    return np.stack((p,v),1)[None]


class LagMotionTests(unittest.TestCase):
    def test_blind_translation_and_signed_lag(self):
        x=motion(4.)
        seen=np.ones((1,12),bool)
        for delay in (-7,0,5,15):
            y=x[:,RECEIPTS-delay].copy()
            y[:,:,0]+=[26.,-13.]
            m=align(x,y[:,:TRAIN],seen[:,:TRAIN])
            self.assertEqual(m.status[0],0)
            self.assertTrue((TICKS[m.choice]==delay).all())
            _,s,v=evaluate(x,y[:,TRAIN:],seen[:,TRAIN:],m,delay)
            self.assertEqual(s[0],0)
            np.testing.assert_allclose(v[0,1:],[[26.,-13.]]*4,atol=1.e-9)
            y[:,TRAIN:,0]+=100.
            _,_,w=evaluate(x,y[:,TRAIN:],seen[:,TRAIN:],m,delay)
            np.testing.assert_allclose(w-v,100.,atol=1.e-9)

    def test_straight_path_and_no_holdout(self):
        x=motion(0.)
        seen=np.ones((1,12),bool)
        y=x[:,RECEIPTS-5]
        s=align(x,y[:,:TRAIN],seen[:,:TRAIN])
        self.assertEqual(STATUS[s.status[0]],'weak_motion')
        self.assertTrue((s.choice==-1).all())
        _,_,v=evaluate(x,y[:,TRAIN:],seen[:,TRAIN:],s,5)
        self.assertTrue(np.isnan(v[0,1:-1]).all())
        self.assertEqual(v[0,0,0],-15.)
        x=motion(3.)
        s=align(x,x[:,RECEIPTS[:TRAIN]],seen[:,:TRAIN])
        _,r,v=evaluate(x,y[:,TRAIN:],~seen[:,TRAIN:],s,5)
        self.assertEqual(STATUS[r[0]],'no_holdout')
        self.assertTrue(np.isnan(v).all())

    def test_common_support(self):
        x=motion(4.)
        seen=np.zeros((1,TRAIN),bool)
        seen[:,:4]=True
        y=x[:,RECEIPTS[:TRAIN]].copy()
        self.assertEqual(align(x,y,seen).status[0],2)
        seen[:]=True
        x[:,5]=np.nan
        s=align(x,y,seen)
        self.assertFalse(s.eligible[0,0])
        self.assertEqual(s.eligible.sum(),7)
        with self.assertRaises(ValueError):
            align(x,y[:,:3],seen)


if __name__=='__main__':
    unittest.main()
