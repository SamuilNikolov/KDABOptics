import json
import unittest

import numpy as np

from . import return_pair
from .rebound import FEATURES,fit
from .rebound_trials import CASES as SOURCE
from .return_model import MODEL,validate,scores,banks
from .return_trials import CASES,FIRST,N,age_ramp,clips,design
from .return_results import layout
from .return_stream import Comparison,Screens,demo
from .track_review import Review
from .test_rebound import track


class ReturnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = validate(json.loads(MODEL.read_text()))

    def test_ramp_preserves_correlated_measurements(self):
        t = np.arange(12.)
        def pos(u):
            return np.column_stack((u*40.,np.zeros((len(u),2))))
        vel = np.tile([40.,0.,0.],(len(t),1))
        data = dict(pulse=t,point=pos(t)+2.,velocity=vel-.5)
        a = age_ramp(pos,data,t,t-.6,5.)
        np.testing.assert_allclose(a['point'][:,0]-data['point'][:,0],
                                   [0.]*6+[-12.]+[-24.]*5)
        np.testing.assert_allclose(a['velocity'],data['velocity'])
        np.testing.assert_allclose(a['axis'],vel/40.)

    def test_independent_continuous_layout(self):
        self.assertEqual(len(SOURCE),len(CASES))
        with self.assertRaises(ValueError):
            design(FIRST-1,clips('test')[0])
        with self.assertRaises(ValueError):
            design(FIRST,clips('train')[0])
        draws = [design(i,name) for i in range(FIRST,FIRST+N) for name in clips('test')]
        self.assertEqual(len(draws),len(set(draws)))
        self.assertTrue(all(10<=m<65 and -3<=t<3 for m,t in draws))
        for transfer in (False,True):
            masks = list(layout(transfer))
            for c in {row[0] for row in masks}:
                case = [row[1:] for row in masks if row[0]==c]
                base = case[0][2]
                for j in (0,1):
                    subset = [r[2] for r in case if r[j]!='all']
                    np.testing.assert_equal(np.sum(subset,axis=0),base)

    def test_no_score_on_unlinked_or_invalid_input(self):
        x = np.stack([fit(track(40.,0.)),fit(track(-45.,0.))])
        d,v = scores(x,self.spec['weights'])
        np.testing.assert_equal(d,x[:,0,0])
        for values in v.values():
            self.assertTrue(np.isfinite(values).all())
        x[:,0,FEATURES.index('gain')] = 0.
        for values in scores(x,self.spec['weights'])[1].values():
            self.assertTrue(np.isneginf(values).all())
        with self.assertRaises(ValueError):
            banks(np.zeros((2,3,len(FEATURES)+1)))
        with self.assertRaises(ValueError):
            validate(dict(self.spec,target=.5))

    def test_joint_cut_and_tie(self):
        pair = json.loads(return_pair.MODEL.read_text())
        x = np.stack([fit(track(40.,0.)),fit(track(-45.,0.))])
        bank = return_pair.branches(x,self.spec['weights'])
        combined = return_pair.combine(bank,pair['scales'])
        self.assertEqual(set(combined),set(return_pair.MODES))
        for k in return_pair.MODES:
            self.assertGreaterEqual(combined[k][1][0],0.)
            self.assertLessEqual(combined[k][1][1],0.)
        tie = {k:(np.zeros(1),np.array([1. if k=='camera' else -1.])) for k in bank}
        scales = dict.fromkeys(bank,(0.,1.))
        for score,d in return_pair.combine(tie,scales).values():
            self.assertEqual(d[0],1.)
        with self.assertRaises(ValueError):
            return_pair.combine(tie,dict(scales,camera=(0.,0.)))

    def test_ignores_sign_and_future(self):
        x = np.stack([fit(track(35.,0.)),fit(track(60.,0.))])
        weights = self.spec['weights']
        d,a = scores(x,weights)
        flipped = x.copy()
        flipped[:,:,0] *= -1.
        other,b = scores(flipped,weights)
        np.testing.assert_equal(other,-d)
        prefix = scores(x[:1],weights)[1]
        for key in a:
            np.testing.assert_allclose(a[key],b[key])
            self.assertAlmostEqual(a[key][0],prefix[key][0])

    def test_missing_rays_clear_prefix(self):
        screen = Screens()
        a = track(60.,0.)
        for i,row in enumerate(a[:4]):
            self.assertFalse(screen.push(row,float(i)))
        self.assertFalse(screen.push(np.zeros(a.shape[1]),4.))
        self.assertEqual(len(screen.history),0)
        for i,row in enumerate(a[5:9],5):
            self.assertFalse(screen.push(row,float(i)))
        self.assertEqual(screen.evaluated,0)

    def test_keyed_demo_preserves_review_and_causality(self):
        events = list(demo('diamond',60.))
        out = list(Comparison('DEMO').run(events))
        prior = list(Review('DEMO').run(events))
        self.assertEqual([r for r in out if r['kind'] in ('initial','revision')],prior[:-1])
        hits = [r for r in out if r['kind']=='timing_screen']
        self.assertEqual(len(hits),8)
        self.assertEqual(len(set(r['method'] for r in hits)),len(hits))
        self.assertTrue(all(55.<r['along_m']<65. and r['decision_s']<=r['emitted_s'] for r in hits))
        end = hits[0]['emitted_s']
        replay = Comparison('DEMO').run(e for e in events if e['arrival_s']<=end)
        self.assertEqual([r for r in replay if r['kind']=='timing_screen'],
                         [r for r in hits if r['emitted_s']<=end])
        blind = Comparison('DEMO').run(e for e in events if e['kind']!='frame')
        self.assertFalse(any(r['kind']=='timing_screen' for r in blind))
        self.assertFalse(any(r['kind']=='timing_screen'
                             for r in Comparison('DEMO').run(demo('diamond',0.))))
        with self.assertRaises(ValueError):
            list(demo('diamond',np.nan))
