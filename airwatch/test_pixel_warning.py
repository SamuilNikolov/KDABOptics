import unittest
import numpy as np

from .pixel_warning import ONSET, TICKS, analyze, lag, reference
from .pixel_warning_report import measure
from .turn_sync import unit


class PixelWarnings(unittest.TestCase):
    def test_one_frame(self):
        x=np.arange(480*3,dtype=float).reshape(480,3)
        x[ONSET+8]=np.nan
        before=x.copy()
        a=lag(x,1)
        np.testing.assert_equal(a[:ONSET],x[:ONSET])
        np.testing.assert_equal(a[ONSET:],x[ONSET-1:-1])
        np.testing.assert_equal(x,before)
        with self.assertRaises(ValueError):
            lag(x,-1)

    def test_prefix_and_scale(self):
        angle=np.full(480,.01)
        angle[TICKS[0]:]=-.9
        n,ref=reference(angle,120,.001)
        self.assertEqual(n,60)
        self.assertEqual(ref['robust'],(.01,.001))
        self.assertIsNone(reference(angle,121,.001)[1]['robust'])
        self.assertIsNone(reference(angle,None,.001)[1]['centered'])

    def test_replay_and_missing(self):
        eyes=np.array([[0.,0.,0.],[0.,200.,0.]])
        x=np.tile([1000.,150.,50.],(480,1))
        a=unit(x-eyes[0])
        b=unit(x-eyes[1])
        angle,n,ref,d,states,status=analyze(eyes,a,b,66,.0001)
        self.assertFalse(status.any())
        self.assertFalse(d['nominal','long4'].warning.any())
        np.testing.assert_allclose(states[:,0],x[TICKS],atol=1.e-6)
        angle,n,ref,d,states,status=analyze(eyes,a,b,None,.0001)
        self.assertTrue((status==1).all())
        self.assertFalse(d['nominal','long4'].warning.any())
        self.assertTrue(np.isnan(angle).all())

    def test_no_credit_for_old_alert(self):
        y=np.zeros((3,len(TICKS)),bool)
        q=np.ones_like(y)
        q[2]=False
        x=np.zeros((*y.shape,11))
        y[0,10]=True
        control=(np.ones(3,bool),q,y,x)
        change=y.copy()
        change[:2,25]=True
        result=measure(control,(*control[:2],change,x),[0,1,2])
        self.assertEqual(result['new_warning'],1)
        self.assertEqual(result['early'],1)
        self.assertEqual(result['quiet_control'],1)
        self.assertEqual(result['median_new_s'],.5)


if __name__=='__main__':
    unittest.main()
