import unittest
import numpy as np

from .heldout_alarm import calibrate, crossing, features


class HoldoutTests(unittest.TestCase):
    def test_exclude_every_view(self):
        x=np.array([[1000.],[.3],[.2],[.1],[900.],[np.nan]])
        threshold,ids=calibrate(x,['a','b','c','d','a','e'],'a',.95)
        self.assertEqual(ids,[1,2,3])
        self.assertEqual(threshold,.3)
        self.assertEqual(crossing(np.array([.3,.301]),threshold),1)
        self.assertEqual(crossing(np.array([np.nan]),threshold),-2)
        self.assertEqual(crossing(np.array([.3]),threshold),-1)
        threshold,_=calibrate(x,['a','b','b','c','a','e'],'a',.95)
        self.assertIsNone(threshold)

    def test_no_future_and_change(self):
        x=np.zeros(180)
        x[90:]=.02
        t=np.array([80,89,104])
        full=features(x,t,.01)
        np.testing.assert_allclose(full[:,:2],features(x[:90],t[:2],.01))
        self.assertAlmostEqual(full[2,-1],2.)
        self.assertAlmostEqual(full[4,-1],2.)
        x[:90]=np.nan
        self.assertTrue(np.isnan(features(x,t,.01)[2,-1]))
        with self.assertRaises(ValueError):
            features(x,t,0.)


if __name__=='__main__':
    unittest.main()
