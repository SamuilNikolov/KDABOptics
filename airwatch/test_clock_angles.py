import unittest

import numpy as np

from .clock_angles import angular_rate,summarize,rows,job


class ClockAngles(unittest.TestCase):
    def test_early_only(self):
        t=np.arange(480)/30.
        theta=np.deg2rad(t*.17)
        rays=np.stack([np.cos(theta),np.sin(theta),np.zeros_like(t)],axis=1)
        rays[(t<1.3)|(t>=6.7)]=np.nan
        rate,n=angular_rate(t,rays)
        self.assertEqual(n,162)
        self.assertAlmostEqual(rate,.17,5)
        with self.assertRaises(ValueError):
            angular_rate(t[:70],rays[:70])

    def test_denominators(self):
        a=np.zeros((3,len(job.FIELDS)))
        a[:,0]=10
        a[:,1]=[5,0,8]
        a[0,6]=1
        a[2,7]=6
        r=summarize(a)
        self.assertEqual(r['control_false'],.2)
        self.assertIsNone(r['plus_hit'])
        self.assertEqual(r['minus_hit'],.75)

    def test_only_selected_views_and_magnitude(self):
        shape=(4,len(job.CASES),len(job.SIZES),3,len(job.METHODS),len(job.FIELDS))
        counts=np.zeros(shape)
        counts[[1,3],:,job.SIZES.index(40),:,:,0]=5
        counts[0,:,:,:,:,0]=100
        counts[:,0,job.SIZES.index(20),:,:,0]=100
        result=list(rows({('a',.17):[(3,130),(1,155)]},counts,5))
        self.assertEqual(len(result),len(job.CASES)*len(job.METHODS))
        self.assertTrue(all(r['trials_per_arm']==10 for r in result))
        self.assertEqual(result[0]['min_support'],130)
