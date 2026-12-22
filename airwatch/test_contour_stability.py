"""Offline integrity checks for cross-seed contour reports."""
from itertools import product
import unittest

from .contour_stability import (AIRFRAMES,ARMS,GROUPS,MODELS,PASSES,aggregate,analyze,counts,
                                COATS,finishes,pair_counts,training_signature)


def fixture():
    paint = [dict(actor=a,phase=p,experiment='Pair1',rule='published',ticks=540,exposures=2700,
                  missed=10,base_correct=2000,base_wrong=5,base_abstained=685,base_all_correct=251,
                  variant_correct=2050,variant_wrong=4,variant_abstained=636,variant_all_correct=253,
                  gained=55,lost=5) for a,p in product(AIRFRAMES,PASSES)]
    weather = []
    for g,a,arm in product(GROUPS,('all',*MODELS),ARMS):
        n = len(MODELS) if a=='all' else 1
        extra = int(arm=='Contour')
        weather.append(dict(actor=a,group=g,run='Pair1'+arm+'Weather',visible=10*n,missed=n,
                            correct=(6+extra)*n,wrong=n,abstained=(2-extra)*n,observations=12*n,
                            secondary=3*n,secondary_correct=n,secondary_wrong=n,secondary_calls=2*n))
    return paint,weather


class StabilityTests(unittest.TestCase):
    def test_same_finish_matching(self):
        paint,_ = fixture()
        clips = []
        for r in paint:
            r.update(variant_wrong=5,variant_abstained=635)
            for c in COATS:
                clips.append(dict(actor=r['actor'],phase=r['phase'],coat=c,experiment='Pair1',
                                  base_correct=400,variant_correct=410,base_wrong=1,variant_wrong=1,
                                  base_missed=2,variant_missed=2,base_abstained=137,variant_abstained=127))
        result = list(finishes('Pair1',reversed(clips),paint))
        self.assertEqual(len(result),80)
        self.assertEqual([r['delta'] for r in result if r['group']=='paint_blue' and r['metric']=='correct'],
                         [10]*4)
        clips[0].update(base_correct=399,base_abstained=138)
        with self.assertRaisesRegex(ValueError,'disagree'):
            list(finishes('Pair1',clips,paint))

    def test_count_and_denominator(self):
        rows = list(counts('Pair1',*fixture()))
        self.assertEqual(len(rows),62)
        for r in rows:
            if r['metric']=='all_correct':
                self.assertEqual((r['n'],r['delta']),(540,2))
            if r['metric']=='secondary_correct':
                self.assertEqual((r['n'],r['delta']),(15,0))
            if r['actor']=='DA62' and r['group']=='WX_Heavy' and r['metric']=='correct':
                self.assertEqual((r['n'],r['delta']),(10,1))

    def test_corrupt_or_incomplete(self):
        for k,x in [('missed',11),('lost',0),('rule','candidate'),('experiment','Pair2')]:
            p,w = fixture()
            p[0][k] = x
            with self.assertRaises(ValueError):
                list(counts('Pair1',p,w))
        for k,x in [('group','unseen'),('observations',0),('correct',0),('secondary_calls',0)]:
            p,w = fixture()
            w[0][k] = x
            with self.assertRaises(ValueError):
                list(counts('Pair1',p,w))
        p,w = fixture()
        with self.assertRaises(ValueError):
            list(counts('Pair1',p+p[:1],w))
        with self.assertRaises(ValueError):
            list(counts('Pair1',p,w[:-1]))

    def test_signed_effects(self):
        records = {i:[pair_counts('DA42','landing','paint','correct',20,a,b)]
                   for i,(a,b) in enumerate([(10,15),(19,16),(9,9)],1)}
        row, = aggregate(records)
        self.assertEqual((row['mean_delta'],row['min_delta'],row['max_delta']),(.667,-3,5))
        self.assertEqual((row['positive'],row['negative'],row['tied']),(1,1,1))
        records[2][0]['n'] = 21
        with self.assertRaises(ValueError):
            list(aggregate(records))
        with self.assertRaises(ValueError):
            list(aggregate({1:records[1]}))
        with self.assertRaises(ValueError):
            analyze([811,811])

    def test_training_signature(self):
        def recipe(seed,epochs):
            return dict(training=dict(experiment='Pair'+str(seed),seed=seed,epochs=epochs,
                                      initial_sha256=str(seed),batch_sha256='b'+str(seed)),
                        models={a:dict(consistency=i) for i,a in enumerate(ARMS)},fixed={'net':'same'})
        sig,ids = training_signature(recipe(1,9),'Pair1',1)
        other,ids2 = training_signature(recipe(2,9),'Pair2',2)
        self.assertEqual(sig,other)
        self.assertNotEqual(ids,ids2)
        self.assertNotEqual(sig,training_signature(recipe(2,10),'Pair2',2)[0])
        with self.assertRaises(ValueError):
            training_signature(recipe(1,9),'Pair1',2)
