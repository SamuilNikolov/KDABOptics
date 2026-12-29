import unittest
import numpy as np

from .vector_confirm import compare,tally


class VectorConfirmTests(unittest.TestCase):
    def test_no_vote_repeated(self):
        x=np.full((1,4,2),np.nan)
        x[0,0]=[22.,1.]
        truth=np.zeros_like(x)
        a=compare(x,'mean1')
        b=compare(x,'pair20')
        np.testing.assert_array_equal(a.status[0],[4,0,0,0])
        np.testing.assert_array_equal(b.status[0],[1,0,0,0])
        self.assertTrue(tally(a,truth,0)['event'][0])
        self.assertFalse(tally(b,truth,0)['usable'][0])
        x[0,3]=[23.,-1.]
        c=compare(x,'pair20')
        np.testing.assert_array_equal(c.status[0],[1,0,0,4])
        self.assertFalse(tally(c,truth,0)['by_three'][0])

    def test_tail_and_retracted_alert(self):
        x=np.array([[[50.,0.],[-5.,0.],[5.,0.],[5.,0.]]])
        a=compare(x,'mean2')
        b=compare(x,'pair15')
        np.testing.assert_array_equal(a.status[0],[1,4,2,2])
        np.testing.assert_array_equal(b.status[0],[1,3,2,2])
        truth=np.zeros_like(x)
        truth[...,0]=-25.
        stats=tally(a,truth,-25)
        self.assertTrue(stats['withdrawn'][0])
        self.assertTrue(stats['first_reverse'][0])
        self.assertFalse(stats['event'][0])
        self.assertFalse(tally(b,truth,-25)['ever'][0])

    def test_boundary_and_missing(self):
        a=np.array([[[20.,0.],[20.,0.],[15.,0.],[25.,0.]]])
        b=compare(a,'pair20')
        np.testing.assert_array_equal(b.status[0],[1,4,2,4])
        a[0,1,0]=np.nan
        with self.assertRaises(ValueError):
            compare(a,'mean1')


if __name__=='__main__':
    unittest.main()
