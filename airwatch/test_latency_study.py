"""Small deterministic tests that need no camera cache."""
from copy import deepcopy
from pathlib import Path
import unittest

import numpy as np

from .freshness_trials import draw
from .latency_bank import FEATURES,PROFILES,RULES,SHIFTS,histories,simulate
from .latency_study import calibration,first,predict,summarize,train,vectorize


def event(estimate,image=4.,identity='verified',early=False):
    x = [0.]*len(FEATURES)
    x[1],x[3],x[13] = estimate,50.,image
    return [3.,int(early),identity,1<<RULES.index('joint'),x]


def study(sizes):
    for k in sizes:
        yield dict(profile='x',rows={'0':[event(k)],'25':[event(k+25)]})


class TestLatency(unittest.TestCase):
    def test_fixture(self):
        name = 'cross_40_750'
        scene = draw(name,933,Path('.'),None)
        data = list(histories(scene,933,name))
        self.assertEqual(tuple(r[0] for r in data),PROFILES)
        _,start,_,packets,repeats = data[1]
        for i,(fix,states) in packets.items():
            self.assertEqual(states[0],fix.point)
            for d,q in states.items():
                self.assertAlmostEqual(np.linalg.norm(np.subtract(q,fix.point)),
                                       abs(d) if scene[7][i]>=start else 0.)
        rows = simulate(scene,start,packets,repeats)
        self.assertEqual(tuple(rows),SHIFTS)
        self.assertTrue(rows[-50])
        self.assertTrue(all(len(x)==len(FEATURES) for seq in rows.values() for *_,x in seq))

    def test_holdout(self):
        for use_image in (False,True):
            model = train(study(range(10)),use_image,8)
            model['threshold'] = calibration(study([1,2,3]),model,0.)
            clean = event(1)
            self.assertNotIn('net',first([clean],{'net':model}))
            hit = event(29)
            altered = deepcopy(hit)
            altered[:4] = [-1.,1,'unknown',0]
            for row in [hit,altered]:
                self.assertIn('net_image',first([row],{'net':model}))
            self.assertEqual(first([],{'net':model}),{})
            with self.assertRaises(ValueError):
                calibration([],model)
            self.assertTrue(np.isfinite(predict(model,[event(29,None)[4]])).all())

    def test_ablation(self):
        a,b = event(25)[4],event(25)[4]
        b[13:19] = [None,1.,.8,1.,1.,3.]
        m = vectorize([a,b],False)
        np.testing.assert_array_equal(m[0],m[1])

    def test_first_response_and_matched_controls(self):
        data = [dict(profile='hidden',rows={'0':clean,'25':[hit,event(25)]})
                for clean,hit in [([],event(25)),([event(20)],event(25)),([],event(-25)),
                                  ([],event(25,identity='unknown')),([],event(25,early=True)),
                                  ([],event(44))]]
        row = next(r for r in summarize(data,{}) if r['method']=='joint')
        self.assertEqual([row[k] for k in ('n','false','raw','identity_failed','signed','within5')],
                         [6,1,6,1,2,1])
