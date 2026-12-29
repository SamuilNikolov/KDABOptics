import unittest
import numpy as np

from .delay_limits import decide, limits, residual


class LimitTests(unittest.TestCase):
    def test_delay_cap_and_disjoint(self):
        p=np.array([[.2,.2,.2,.2]])
        tag=np.array([[np.nan,.59,.56,.7]])
        received=np.array([[True,True,True,False]])
        x=limits(p,tag,received,250,'strict')
        np.testing.assert_allclose(x.low,[[.13,np.nan,np.nan,np.nan]])
        # The 10 ms conflict at .56 is real before camera error is added.
        np.testing.assert_array_equal(x.conflict,[[False,True,True,False]])
        np.testing.assert_allclose(x.high,[[.52,np.nan,np.nan,np.nan]])
        y=limits(p,tag,received,250,'range')
        self.assertFalse(y.conflict.any())
        np.testing.assert_allclose(y.high,[[.52,.52,.52,np.nan]])

    def test_no_future_or_dropped_time(self):
        p=np.zeros((1,6))
        tag=np.array([[np.nan,.9,np.nan,.8,np.nan,.7]])
        received=np.ones_like(p,dtype=bool)
        received[0,1]=False
        age=limits(p,tag,received,250,'release')
        np.testing.assert_array_equal(age.reset,[[False,False,False,True,False,False]])
        np.testing.assert_allclose(age.high,[[.32,np.nan,.32,.87,1.07,.77]])
        np.testing.assert_allclose(age.low,[[-.07,np.nan,-.07,.73,-.07,.63]])
        for stop in range(1,7):
            sub=limits(p[:,:stop],tag[:,:stop],received[:,:stop],250,'release')
            np.testing.assert_allclose(age.high[:,:stop],sub.high)

    def test_touch_and_interval(self):
        p=np.full((1,2),.2)
        tag=np.full((1,2),.55)
        ok=np.ones_like(p,dtype=bool)
        a=limits(p,tag,ok,250,'strict')
        self.assertFalse(a.conflict.any())
        ok[0,1]=False
        v=np.full_like(p,50.)
        r=residual(v,v,np.zeros_like(p),v,ok,a)
        np.testing.assert_allclose(r,[[[24.,26.],[np.nan,np.nan]]])

    def test_reset_severs_confirmation(self):
        x=np.array([[1,1,2,1,3,1,1,1,1]])
        reset=np.zeros((1,13),bool)
        reset[0,6]=True
        self.assertEqual(decide(x,reset).tolist(),[[2,1,2,2,3,1,1,1,1]])
        reset[0,6]=False
        reset[0,5]=True
        self.assertEqual(decide(x,reset).tolist(),[[2,2,2,1,3,1,1,1,1]])
        reset[0,5]=False
        reset[0,10]=True
        self.assertEqual(decide(x,reset)[0,6:8].tolist(),[2,1])

    def test_edge_conditions(self):
        p=np.zeros((2,13))
        with self.assertRaises(ValueError):
            limits(p,p,p==0,250,'open')
        with self.assertRaises(ValueError):
            limits(p,p,p,250,'release')
        with self.assertRaises(ValueError):
            decide(p,p==0)
