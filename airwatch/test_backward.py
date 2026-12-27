import json
import unittest

import numpy as np

from . import backward_alternate as alternate
from . import backward_model as model
from . import backward_overlap as overlap
from . import backward_results as results
from . import backward_stream as replay
from .test_relative_clock import track


class BackwardTests(unittest.TestCase):
    def test_model_contract(self):
        spec = model.validate(json.loads(model.MODEL.read_text()))
        self.assertEqual(spec['weights']['short']['motion']['n'],66860)
        self.assertEqual(spec['weights']['mixed']['motion']['n'],138481)
        spec['weights']['mixed']['motion']['sd'][7] = 0.
        with self.assertRaises(ValueError):
            model.validate(spec)
        with self.assertRaises(ValueError):
            replay.First('unsupported')

    def test_replay_exposes_age_tradeoff(self):
        def run(d,age,budget):
            return list(replay.Replay('DEMO',budget).run(replay.demo(d,age)))
        self.assertFalse(run(0.,.8,'standard'))
        a, = run(-110.,.8,'standard')
        self.assertEqual(a['direction'],'behind')
        self.assertAlmostEqual(a['comparison_s'],8.2)
        self.assertLess(a['comparison_s'],a['decision_s'])
        self.assertAlmostEqual(a['estimate_m'],-110.,delta=1.)
        self.assertEqual(len(run(0.,2.5,'standard')),1)
        self.assertFalse(run(0.,2.5,'expanded'))
        self.assertFalse(run(-110.,.8,'expanded'))
        self.assertEqual(run(110.,.8,'expanded')[0]['direction'],'ahead')
        guarded, = replay.Replay('DEMO','standard',constrain=True).run(replay.demo(-110.,.8))
        self.assertEqual(guarded['backward_rule'],'constrained')
        self.assertLess(guarded['age_only_span_m'][1],-10.)

    def test_link_break_and_invalid_rows(self):
        rule = replay.First()
        a,_ = track(shift=0.)
        rule.push(a[0])
        with self.assertRaises(ValueError):
            rule.push(a[0])
        with self.assertRaises(ValueError):
            rule.push(a[1,:-1])
        rule.push(np.zeros_like(a[0]))
        self.assertFalse(rule.history)
        with self.assertRaises(ValueError):
            list(replay.demo(-10.,-1.))

    def test_matched_age_assignment(self):
        for split,module in [('dev',model.extended),('test',alternate)]:
            role,first,n = module.SETS[split]
            name = module.clips(role)[0]
            for seed in range(first,first+n):
                a = model.study.design(split,seed,name)
                b = module.design(split,seed,name)
                self.assertEqual(a[:3],b[:3])
                short,long = sorted([a[3],b[3]])
                self.assertAlmostEqual((short-.1)*2.7,(long-.1)*1.7)
                self.assertTrue(.1<=short<=1.8 and .1<=long<=2.8)
            with self.assertRaises(ValueError):
                module.design('test' if split=='dev' else 'dev',first,name)

    def test_timing_profiles(self):
        t = np.arange(-2.,12.,.5)
        p = model.study.profiles(t,np.random.default_rng(42))
        self.assertEqual(tuple(p),model.study.CASES)
        for v in p.values():
            self.assertTrue(np.all((0.<=v)&(v<=1.)))
        np.testing.assert_allclose(p['step']+p['clear'],1.)
        np.testing.assert_allclose(p['queue'],p['step']*.5)
        self.assertTrue((np.diff(p['gradual'])>=0.).all())

    def test_equivalent_shift_and_hidden_age(self):
        a,_ = track(shift=-50.,delay=.5)
        b,_ = track(shift=0.,delay=1.5)
        np.testing.assert_allclose(a,b,atol=1.e-10)
        np.testing.assert_allclose(self.features(a),self.features(b),atol=1.e-10)

    @staticmethod
    def features(x):
        f = model.prior.api.transport.features(x,np.array([len(x)]))
        return model.motion(x,f)

    def test_causality_and_reset(self):
        x,_ = track(n=16,shift=-90.)
        before = self.features(x[:9])
        x[9:,3] += 350.
        x[:,[2,9]] += 600.
        after = self.features(x)
        self.assertEqual(before.shape,(9,model.WIDTH))
        np.testing.assert_allclose(before,after[:9],atol=1.e-10)
        x[7,1] = 1.
        np.testing.assert_allclose(self.features(x)[7:],self.features(x[7:]),atol=1.e-10)

    def test_no_orientation_id(self):
        x,_ = track(n=16,shift=-65.)
        before = self.features(x)
        for j in (3,6,10):
            x[:,j:j+2] = x[:,[j+1,j]]*[-1.,1.]
        np.testing.assert_allclose(self.features(x),before,atol=1.e-9)

    def test_overlap_extreme_rules(self):
        z = np.zeros((overlap.SAMPLES,overlap.STEPS),bool)
        z[:,17:] = True
        a = overlap.compare(z,17,5)
        self.assertEqual(a['negative_control'],0)
        self.assertEqual(a['behind_pct'],a['bound_pct'])
        self.assertAlmostEqual(overlap.ceiling(5,17,.01),5/17+.01)
        z[:] = True
        a = overlap.compare(z,27,15)
        self.assertEqual(a['supported'],0)
        self.assertEqual(a['bound_pct'],100.)
        with self.assertRaises(ValueError):
            overlap.ceiling(4,0,.01)

    def test_straight_geometry(self):
        rows,ns = overlap.tracks(40.)
        visible = model.prior.api.transport.features(rows,ns)
        self.assertEqual(visible['valid'].sum(),len(ns)*(overlap.N-1))
        x = rows.reshape(overlap.SAMPLES,overlap.STEPS,overlap.N,-1)
        np.testing.assert_allclose(x[:,0,:7],x[:,5,:7])
        np.testing.assert_allclose(x[:,0,7:,3]-20.,x[:,5,7:,3])

    def test_paired_counts(self):
        v = {k:np.zeros(30,bool) for k in results.KEYS}
        b = {k:x.copy() for k,x in v.items()}
        v['behind'][0:3] = True
        b['behind'][2:5] = True
        a = results.contrasts(v,b)
        self.assertEqual(a['behind_added'],2)
        self.assertEqual(a['behind_lost'],2)
        self.assertEqual(a['behind_pp'],0.)
