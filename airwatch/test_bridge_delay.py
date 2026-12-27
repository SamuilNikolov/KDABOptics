"""Checks for the long-age screen and its paired timing draws."""
import unittest

import numpy as np

from . import bridge_delay as model
from . import bridge_delay_results as results
from . import bridge_delay_stream as replay


class DelayTests(unittest.TestCase):
    def test_size_age_balance(self):
        study = model.study
        for split in ('fit','cal','held'):
            role,start,n = study.SETS[split]
            for name in study.clips(role):
                cells = np.zeros((4,4),int)
                for i in range(16):
                    amount,sign,age = study.design(split,start+i,name)
                    j = next(j for j,(a,b) in enumerate(study.AGES) if a<=age<b)
                    lo,hi = study.broad.BINS[i%4]
                    self.assertTrue(lo<=amount<hi)
                    self.assertIn(sign,(-1.,1.))
                    cells[i%4,j] += 1
                np.testing.assert_array_equal(cells,np.ones((4,4)))

    def test_extreme_only_changes_age(self):
        study = model.study
        _,start,n = study.SETS['held']
        for name in study.clips('test'):
            for seed in (start,start+13,start+n-1):
                a,b = (study.design(split,seed,name) for split in ('held','extreme'))
                self.assertEqual(a[:2],b[:2])
                self.assertTrue(a[2]<4.8<=b[2]<6.)
                j = next(j for j,(u,v) in enumerate(study.AGES) if u<=a[2]<v)
                u,v = study.AGES[j]
                self.assertAlmostEqual((a[2]-u)/(v-u),(b[2]-4.8-.3*j)/.3)

    def test_rank_and_ties(self):
        z = np.arange(1000.)
        self.assertEqual(model.cut(z,1,.001),999.)
        self.assertEqual(model.cut(z,1,.005),995.)
        z[995:] = 995.
        self.assertFalse((z>model.cut(z,1,.005)).any())

    def test_group_uses_maximum(self):
        z = np.full((100,9),-np.inf)
        z[:,2] = np.arange(100)
        z[0,5] = 105.
        self.assertEqual(model.cut(z.ravel(),9,.01),105.)
        self.assertEqual(model.cut(z.ravel(),9,.05),96.)

    def test_bad_inputs(self):
        for x,b,a in (([1.],1,.01),([1.]*17,9,.2),([np.inf]*200,1,.01),
                      ([-np.inf]*200,1,.01),([np.nan]*200,1,.01),([1.]*10,1,1.)):
            with self.assertRaises(ValueError):
                model.cut(x,b,a)

    def test_calibrate_uses_controls_only(self):
        idx = np.arange(27*200)
        f = dict(issued=np.ones(len(idx),bool),index=idx)
        z = np.where(idx%3==0,idx//3,1.e9)
        cuts = model.calibrate(f,dict.fromkeys(model.METHODS,z))
        self.assertEqual(cuts['level']['one_per_thousand'],1799.)
        self.assertEqual(cuts['level']['group_one_percent'],1790.)
        bad = dict.fromkeys(model.METHODS,z[:-1])
        with self.assertRaises(ValueError):
            model.calibrate(f,bad)

    def test_directional_pairing(self):
        # The first backward arm is on target but its control had a forward
        # candidate. Only the second shift has a completely silent control.
        f = dict(index=np.array([2,5,6,8]),issued=np.isin(np.arange(270),[0,2,5,6,8]))
        t = dict(verified=np.ones(4,bool),y=np.array([-50.,-60.,0.,-70.]))
        status = results.earlier.flags(f,t)
        v = results.outcomes(f,t,status,np.ones(4,bool),t['y'])
        self.assertEqual(v['verified'].sum(),3)
        self.assertEqual(v['paired'].sum(),2)
        self.assertEqual(v['supported'].sum(),1)
        row = results.measure(f,t,status,np.ones(4,bool),t['y'],v,np.ones(90,bool))
        self.assertEqual(row['groups_hit'],1)
        self.assertEqual(row['wrong'],1)

    def test_guard_has_two_strict_tests(self):
        f = dict(speed=np.full(4,50.))
        scores = dict(both=np.array([4.9,4.9,4.8,4.8]))
        thresholds = dict(both=dict(test=4.8))
        calls = {(k,p):v.tolist() for k,p,v in results.gates(
            f,scores,thresholds,np.array([-11.,-10.,-11.,-10.]))}
        self.assertEqual(calls['both','test'],[True,True,False,False])
        self.assertEqual(calls['both_guard','test'],[True,False,False,False])
        self.assertFalse(any(calls['padded','3.6']))

    def test_demo_bounds(self):
        for age in (-1.,np.inf,6.1):
            with self.assertRaises(ValueError):
                list(replay.demo(0.,age))
        with self.assertRaises(ValueError):
            replay.First('typo')

    def test_short_replay(self):
        def run(amount,delay):
            return list(replay.Replay('DEMO').run(replay.demo(amount,delay)))
        self.assertFalse(run(0.,2.8))
        stale, = run(0.,4.8)
        self.assertEqual(stale['prior_direction'],'behind')
        self.assertEqual(stale['direction'],'unresolved')
        self.assertIsNone(stale['estimate_m'])
        self.assertFalse(stale['guard']['passed'])
        shift, = run(-160.,2.8)
        self.assertEqual(shift['direction'],'behind')
        self.assertEqual(shift['candidate_m'],shift['estimate_m'])
        self.assertEqual(run(110.,.8)[0]['direction'],'ahead')

    def test_control_before_shift_is_invariant(self):
        def decision(amount):
            result, = replay.Replay('DEMO').run(replay.demo(amount,4.8))
            self.assertLess(result['comparison_s'],8.)
            return result
        self.assertEqual(decision(0.),decision(-160.))

    def test_invalid_weights(self):
        import json
        spec = model.validate(json.loads(model.MODEL.read_text()))
        spec['fit']['linear']['sd'][0] = 0.
        with self.assertRaises(ValueError):
            model.validate(spec)
