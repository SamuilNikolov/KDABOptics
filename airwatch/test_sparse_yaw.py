import unittest

import numpy as np

from . import sparse_yaw_trials as s
from .sparse_yaw_results import availability
from .test_optical_guard import scene


class SparseReferenceTests(unittest.TestCase):
    def test_consensus_needs_three_sites_and_two_updates(self):
        stamps = np.arange(6)/10.
        ref = np.array([-179.98,0.,179.99,10.])
        a = np.tile(ref+.25,(6,1))
        a = (a+180.)%360.-180.
        a[:4,2:] = np.nan
        a[4:,3] += .65
        median,agree = s.aggregate(stamps,ref,a)
        np.testing.assert_allclose(median[1:],.25)
        self.assertTrue(np.isnan(agree[:4]).all())
        np.testing.assert_allclose(agree[4:],.25)
        self.assertTrue(np.isnan(s.aggregate(stamps[-1:],ref,a[-1:])[1][0]))

    def test_conflict_gap_and_missing_measurements(self):
        a = np.tile([0.,0.,.6,.6],(4,1))
        v = np.zeros(4)
        t = np.array([0.,.1,.2,1.])
        mean,agree = s.aggregate(t,v,a)
        np.testing.assert_allclose(mean,.3)
        self.assertTrue(np.isnan(agree).all())
        a[:,:] = .15
        self.assertTrue(np.isnan(s.aggregate(t,v,a)[1][-1]))
        self.assertTrue(np.isnan(s.aggregate(t,v,a*np.nan)[0]).all())
        with self.assertRaises(ValueError):
            s.aggregate(t[::-1],v,a)
        a[0,1] = np.inf
        with self.assertRaises(ValueError):
            s.aggregate(t,v,a)

    def test_no_future_matches_or_early_delivery(self):
        v = np.zeros(8)
        t = np.arange(15)/10.
        a = np.random.default_rng(19).normal(.3,.02,(15,8))
        a[8:] -= .5
        for whole,early in zip(s.aggregate(t,v,a),s.aggregate(t[:8],v,a[:8]),strict=True):
            np.testing.assert_equal(whole[:8],early)
        out = s.compensate(np.array([0.,.1,.35,.36]),np.array([0.]),np.array([0.]),.1)
        np.testing.assert_equal(out,[np.nan,0.,0.,np.nan])

    def test_occlusion_blanks_both_evidence_and_labels(self):
        raw = scene()
        err = np.zeros(len(raw[2]))
        err[7] = np.nan
        view = s.corrected(raw,err)
        self.assertEqual(view[2][7]['observations'],[])
        self.assertEqual(view[3][7],[])
        self.assertIs(view[2][7],view[5][7][1])
        self.assertTrue(raw[2][7]['observations'])
        self.assertEqual(raw[3][7],[7])
        self.assertEqual(view[2][8],raw[2][8])

    def test_profiles_are_paired(self):
        t = np.arange(480)/30.
        r = s.profiles(t,5.,'case',832008,-1)
        self.assertEqual(tuple(r),s.CASES)
        live = np.isfinite(r['gated'])
        np.testing.assert_equal(r['consensus'][live],r['gated'][live])
        np.testing.assert_equal(r['consensus'][~live],r['yaw'][~live])
        np.testing.assert_equal(r['burst'][:150],r['gated'][:150])
        self.assertTrue(np.isnan(r['blackout'][159]))

    def test_active_histories_include_missing_arms(self):
        r = availability(np.array([1,0,1,0,1],bool),np.array([0,2,1,1,1,0]))
        np.testing.assert_equal(r['active_histories'],[2,1])
        np.testing.assert_equal(r['control_active'],[0,0])
        np.testing.assert_equal(r['active_fixes'],[2,1])
        with self.assertRaises(ValueError):
            availability(np.array([],bool),np.array([0,0]))
