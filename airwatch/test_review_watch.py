import unittest

import numpy as np

from . import review_watch as model
from . import review_watch_stream as stream


class WatchTests(unittest.TestCase):
    def test_same_frame_is_not_another_vote(self):
        rows = np.array([[0,1,1,2],[0,0,1,2]])
        frames = np.array([[10.,10.,10.,11.],[12.,12.,13.,13.]])
        ok = model.freshness(rows,frames)
        np.testing.assert_array_equal(ok,[[True,False,False,True],[True,False,True,False]])
        x = model.levels(np.array([[1.1,1.1,1.1,1.],[.2,2.,1.2,1.2]]),ok)
        np.testing.assert_array_equal(model.decide(x['twice'],1.),[1,2])
        np.testing.assert_array_equal(model.decide(x['distinct'],1.),[-1,-1])
        np.testing.assert_array_equal(model.decide(x['fresh'],1.),[0,2])

    def test_consecutive_requires_unbroken_support(self):
        z = np.array([[2.,.5,2.,2.],[2.,.5,2.,2.]])
        x = model.levels(z,np.array([[1,1,1,1],[1,0,1,1]],bool))
        np.testing.assert_array_equal(model.decide(x['distinct'],1.),[2,2])
        np.testing.assert_array_equal(model.decide(x['consecutive'],1.),[3,2])

    def test_prefix_invariance(self):
        rng = np.random.default_rng(76)
        z = rng.uniform(0.,2.,(500,4))
        mask = rng.random((500,4))>.3
        full = model.levels(z,mask)
        for n in range(1,5):
            head = model.levels(z[:,:n],mask[:,:n])
            for key in model.RULES:
                np.testing.assert_array_equal(head[key],full[key][:,:n])
        for k in ('twice','distinct','consecutive'):
            self.assertFalse(full[k][:,0].any())

    def test_reject_bad_time_and_rule(self):
        with self.assertRaises(ValueError):
            model.freshness(np.array([[1,0]]),np.array([[2.,3.]]))
        with self.assertRaises(ValueError):
            model.decide(np.ones((2,4)),-1.)
        with self.assertRaises(ValueError):
            stream.Watch(rule='bad_rule')

    def test_independent_control_seeds(self):
        study = model.controls
        name = study.paired.clips('train')[0]
        for seed in range(study.START,study.START+study.N):
            a,b = [study.design(split,seed,name) for split in study.SETS]
            self.assertEqual(a[0],b[0])
            self.assertEqual(a[2],b[2])
            self.assertTrue(.1<=a[1]<4.8<=b[1]<6.)
            self.assertAlmostEqual((a[1]-.1)/4.7,(b[1]-4.8)/1.2)
            for module in (study.paired,model.delay.study):
                for _,start,n in module.SETS.values():
                    self.assertFalse(start<=seed<start+n)

    def test_clock_change_preserves_draw(self):
        study = model.controls.paired
        name = study.clips('test')[0]
        _,seed,_ = study.SETS['separate']
        self.assertEqual(study.design('together',seed,name),study.design('separate',seed,name))
        with self.assertRaises(ValueError):
            study.design('together',seed,study.clips('train')[0])

    def test_calibration_and_ties(self):
        spec = dict(cuts=dict(fused=dict(one_per_thousand=dict(
            distinct=dict(nominal=.8,long=1.4)))))
        def limit(key):
            return model.threshold(spec,'fused','one_per_thousand','distinct',key)
        self.assertEqual(limit('original'),1.)
        self.assertEqual(limit('nominal'),.8)
        self.assertEqual(limit('worst'),1.4)
        z = np.full((4,4),1.4)
        np.testing.assert_array_equal(model.decide(z,limit('worst')),[-1]*4)
        np.testing.assert_array_equal(model.decide(z,limit('nominal')),[0]*4)

    def test_report_age_is_not_a_predictor(self):
        n = 5
        ds = np.zeros((n,8))
        ds[:,0] = np.arange(n,dtype=float)
        from .test_relative_clock import track
        data = ds,track(n,-180.,2.8)[0],None,np.array([n])
        f = dict(index=np.array([0]),end=np.array([3]))
        a = list(model.review.views(data,f))
        ds[:,1:] = 1.e4
        ds[:,0] -= 105.
        b = list(model.review.views(data,f))
        for (h,x),(k,y) in zip(a,b,strict=True):
            self.assertEqual(h,k)
            np.testing.assert_array_equal(x['values'],y['values'])

    def test_no_new_evidence_no_repeat(self):
        ok = np.array([[True,False,False,False]])
        out = model.levels(np.full((1,4),1.5),ok)
        self.assertEqual(model.decide(out['twice'],1.).item(),1)
        self.assertEqual(model.decide(out['distinct'],1.).item(),-1)

    def test_demo_is_a_single_resolution(self):
        def run(amount,age,**kwargs):
            return list(stream.Replay('DEMO',**kwargs).run(stream.source.original.demo(amount,age)))
        hit, = run(-210.,2.8)
        self.assertEqual(hit['direction'],'behind')
        self.assertGreaterEqual(hit['fresh_looks'],2)
        self.assertGreater(hit['statistic'],hit['threshold'])
        self.assertGreaterEqual(hit['decision_s'],hit['cutoff_s'])
        self.assertEqual(hit['horizon_s'],6.)
        self.assertAlmostEqual(hit['estimate_m'],-221.38,delta=.1)
        self.assertFalse(run(0.,6.))
        self.assertFalse(run(-160.,2.8))
        false, = run(0.,6.,rule='any',calibration='original')
        self.assertEqual(false['direction'],'behind')
        ahead, = run(110.,.8)
        self.assertEqual(ahead['direction'],'ahead')

    def test_calibrated_policy_shape(self):
        import json
        spec = model.validate(json.loads(model.MODEL.read_text()))
        spec['cuts']['motion']['one_per_thousand']['distinct']['long'] = np.nan
        with self.assertRaises(ValueError):
            model.validate(spec)

    def test_partial_record_cannot_issue_early(self):
        replay = stream.Replay('DEMO')
        trace = stream.source.original.demo(-210.,2.8)
        self.assertEqual(list(replay.run(v for v in trace if v['arrival_s']<10.)),[])
        self.assertFalse(replay.watch.issued)
        self.assertEqual(replay.watch.review.pending,[1.5,3.5,6.])
