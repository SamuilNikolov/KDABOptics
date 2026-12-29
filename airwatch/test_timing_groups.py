import unittest

import numpy as np

from .timing_groups import compare,flags,layout,multiplicities


class TimingGroupTests(unittest.TestCase):
    def test_missing_and_reversal(self):
        y=np.array([[[[3,3,3,3,3,3,3],[1,-1,2,3,0,2,1],[0,2,2,2,2,2,2]]]])
        outcome=flags(y,25)
        np.testing.assert_array_equal(outcome['supported'].ravel(),[False,True,True])
        np.testing.assert_array_equal(outcome['correct_only'].ravel(),[False,False,False])
        np.testing.assert_array_equal(outcome['wrong'].ravel(),[False,True,True])
        np.testing.assert_array_equal(outcome['opposite'].ravel(),[False,True,False])
        np.testing.assert_array_equal(flags(y,15)['correct_only'].ravel(),[False,False,True])

    def test_weather_and_passage(self):
        rows=[(1,'a',10,'wet'),(2,'b',9,'wet'),(3,'a',10,'sun'),(4,'b',9,'sun')]
        self.assertEqual(layout(rows[::-1]),[[3,1],[4,2]])
        for bad in [rows[:3],rows+rows[:1],rows[:3]+[(1,'b',9,'sun')]]:
            with self.assertRaises(ValueError):
                layout(bad)

    def test_matched_noise_cancels(self):
        a=np.array([[[0,1,0]],[[1,0,1]]],bool)
        w=multiplicities(555,3,100)
        self.assertTrue((w.sum(1)==3).all())
        r,_,d=compare(a,~a,np.ones_like(a),w)
        self.assertEqual(r['noise_low'],0.)
        self.assertEqual(r['noise_high'],0.)
        self.assertEqual((r['gained'],r['lost']),(3,3))
        self.assertAlmostEqual(r['lower_without_one'],-33.33333)
        self.assertAlmostEqual(r['upper_without_one'],33.33333)
        np.testing.assert_array_equal(d.sum(0),np.zeros_like(a[0]))

    def test_equal_passage_and_empty_support(self):
        a=np.zeros((3,1,4),bool)
        b=a.copy()
        b[0,0,0]=True
        m=a.copy()
        m[0,0,0]=True
        m[1]=True
        w=multiplicities(5,4,50)
        r,rows,_=compare(a,b,m,w)
        self.assertEqual(r['paired_units'],5)
        self.assertEqual(r['delta'],50.)
        self.assertEqual(r['pooled_after'],20.)
        self.assertEqual(r['no_support'],1)
        self.assertEqual(rows[2]['without_passage'],50.)
        self.assertIsNone(r['noise_high'])
        r,_,_=compare(a,b,a,w)
        self.assertIsNone(r['delta'])
        self.assertEqual(r['paired_units'],0)


if __name__=='__main__':
    unittest.main()
