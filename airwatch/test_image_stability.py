from pathlib import Path
import tempfile
import time
import unittest

import numpy as np

from . import image_stability as study


class StabilityTests(unittest.TestCase):
    def test_group_extremes_match_full_resampling(self):
        rng = np.random.default_rng(38)
        x = rng.integers(0,65,size=(16,32))
        draws = rng.integers(len(x),size=(120,len(x)))
        draws[0] = 0
        draws[1] = np.arange(len(x))
        for k in (1,3,9,32):
            full = np.sort(x[draws].reshape(len(draws),-1),axis=1)[:,-k]
            np.testing.assert_equal(study.resample(x,draws,k),full)

    def test_invalid_seed_maps(self):
        x = np.ones((3,4))
        for y in (np.array([[0,1]]),np.array([[0,0,-1]]),np.array([[1,2,3]]),
                  np.ones((2,3),float)):
            with self.assertRaises(ValueError):
                study.resample(x,y,1)
        x[0,0] = np.nan
        with self.assertRaises(ValueError):
            study.resample(x,np.zeros((1,3),int),1)

    def test_reselect_first_and_preserve_control(self):
        # First shift observation is linked but imprecise. The stronger second is exact.
        idx = np.array([0,0,0])
        t = np.array([1.,2.,3.])
        valid = np.array([False,True,True])
        labels = np.ones(3,bool)
        y = np.array([0.,25.,25.])
        def arm(z,p,truth):
            return idx,t,(valid,np.array(z),np.array(p)),labels,truth
        rows = [arm([0.,1.,0.],[0.,20.,20.],0.*y),arm([0.,2.,3.],[0.,17.,25.],y),
                arm([0.,-2.,-3.],[0.,-17.,-25.],-y)]
        peaks,outside = np.array([3.]),np.array([2.])
        np.testing.assert_equal(study.counts_at(.5,peaks,outside,rows),[1,1,1,0,0])
        np.testing.assert_equal(study.counts_at(1.,peaks,outside,rows),[1,1,0,0,0])
        np.testing.assert_equal(study.counts_at(2.,peaks,outside,rows),[1,0,0,1,1])
        np.testing.assert_equal(study.counts_at(3.,peaks,outside,rows),[0,0,0,0,0])

    def test_paired_signs(self):
        v = study.interval('paired','count',1,np.array([-1,0,1,1,3]))
        self.assertEqual((v['above'],v['below'],v['positive'],v['distinct']),(1,2,3,4))

    def test_published_values(self):
        rows = study.published()
        np.testing.assert_equal(rows['direction'],[13,71,9,241,269])
        np.testing.assert_equal(rows['recalibrated'],[4,12,4,184,32])

    def test_stop_before_loading_archives(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaises(TimeoutError):
                study.evaluate(root,time.time()-1.)
            (root/'STOP').touch()
            with self.assertRaises(TimeoutError):
                study.evaluate(root,time.time()+10.)
