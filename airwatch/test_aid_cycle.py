import json
import unittest

import numpy as np

from . import aid_cycle_floor as f
from .aid_cycle_results import expired
from .test_anchor import empty
from .test_rebound import track


class CurrentProgressTests(unittest.TestCase):
    def test_return_to_zero_then_reverse(self):
        r = track(40.,0.)
        r[7:,3] -= 40.
        r[9:,3] -= 40.
        q = f.extract(r,empty(12),np.array([12]))
        np.testing.assert_allclose(q['pair'][0],[0.]*4+[40.]*3+[0.]*2+[-40.]*3)
        self.assertEqual(q['features'].shape,(12,44))
        np.testing.assert_equal(q['pair'][2],[False]*4+[True]*3+[False]*2+[True]*3)
        self.assertTrue(np.all(q['allow'][0]==q['pair'][0]))

    def test_stop_at_reset_inactive_row_or_triplet(self):
        r = track(60.,0.)
        valid = np.ones(12,bool)
        a = f.progress(r,np.array([6,6]),valid)
        r[6,1] = 1.
        b = f.progress(r,np.array([12]),valid)
        for u,v in zip(a,b,strict=True):
            np.testing.assert_equal(u,v)
        self.assertEqual(b[0][7],0.)
        valid[8] = False
        old,_,_,count = f.progress(r,np.array([12]),valid)
        self.assertEqual(count[9],0)
        self.assertEqual(count[-1],2)
        self.assertEqual(old[-1],0.)

    def test_trapezoid_motion_and_gap(self):
        r = track(0.,0.)
        t = np.arange(12.)*.6
        r[:,2],r[:,3],r[:,6] = t,23.*t+.5*t*t,23.+t
        valid = np.ones(12,bool)
        old,prior,span,count = f.progress(r,np.array([12]),valid)
        np.testing.assert_allclose(old,0.,atol=1.e-10)
        np.testing.assert_allclose(prior,0.,atol=1.e-10)
        np.testing.assert_allclose(span,t)
        np.testing.assert_equal(count,np.arange(12))
        r[7:,2] += 4.
        self.assertEqual(f.progress(r,np.array([12]),valid)[-1][-1],4)

    def test_obsolete_statements_count_histories_once(self):
        y = dict(low=np.array([0.,0.,0.,0.,-30.]),high=np.array([0.,30.,30.,30.,30.]),
                 current=np.array([0.,30.,0.,0.,-30.]))
        r = expired(np.array([20.,20.,20.,20.,15.]),np.array([1,3,1]),y,10.)
        self.assertEqual(r['after_clear'][0],1)
        self.assertEqual(r['wrong_reversal'][0],1)

    def test_frozen_rules_prefix_equivalence(self):
        spec = json.loads(f.MODEL.read_text())
        old = f.validate(spec)
        r = track(-50.,0.)
        def run(a):
            q = f.extract(a,empty(len(a)),np.array([len(a)]))
            return {name:d for name,d,_ in f.limits(q,old,spec,0)}
        full = run(r)
        short = run(r[:8])
        self.assertEqual(len(full),17)
        for k,v in full.items():
            np.testing.assert_allclose(v[:8],short[k])
        spec['weights']['fit_ray']['sd'][0] = 0.
        with self.assertRaises(ValueError):
            f.validate(spec)
