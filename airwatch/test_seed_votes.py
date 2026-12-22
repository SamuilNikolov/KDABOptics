"""Check independence from traversal order and withheld versus missed outcomes."""
from copy import deepcopy
import unittest

from .seed_votes import decisions,tally,vote,verified,error_runs


def frame(name='DA42',call=True):
    return dict(frame=0,t=.2,observations=[dict(track=1,candidate=name,visual_model=name if call else None,
        model_scores={'DA42':.65,'DA62':.35})])


class SeedTests(unittest.TestCase):
    def test_temporal_vote_is_causal(self):
        def series(flag):
            frames = [frame(call=flag) for _ in range(13)]
            for i,f in enumerate(frames):
                f.update(frame=i,t=i*.25)
            return frames
        a,b = series(True),series(False)
        d = decisions({'1':a,'2':b})
        self.assertIsNone(d[5,1]['raw']['strict_until_1.5'])
        self.assertEqual(d[6,1]['raw']['strict_until_1.5'],'DA42')
        self.assertIsNone(d[11,1]['raw']['strict_until_3'])
        self.assertEqual(d[12,1]['raw']['strict_until_3'],'DA42')
        self.assertEqual(decisions({'2':b[:8],'1':a[:8]}),
                         {k:v for k,v in d.items() if k[0]<8})
        for frames in (a,b):
            frames[11]['observations'] = []
        self.assertIsNone(decisions({'1':a,'2':b})[12,1]['raw']['strict_until_3'])
        b[1]['t'] += .01
        with self.assertRaises(ValueError):
            decisions({'1':a,'2':b})

    def test_error_summary_counts_only_assigned_targets(self):
        a = [frame() for _ in range(3)]
        for i,f in enumerate(a):
            f.update(frame=i,t=i*.1)
        a[1]['observations'][0].update(retained=True)
        links = [dict(frame=i,track=1,reference='DA62',match=role)
                 for i,role in enumerate(['secondary','target','target'])]
        r, = error_runs({'1':a},links)
        self.assertEqual((r['first_age_s'],r['last_age_s'],r['wrong'],r['retained']),(.1,.2,2,1))
        self.assertAlmostEqual(r['median_gap'],.3)

    def test_agreement_rules(self):
        for order in ('DA42','DA62'):
            other = 'DA62' if order=='DA42' else 'DA42'
            self.assertTrue(all(v is None for v in vote([order,other],[order,other]).values()))
            r = vote([order,None],[order,order])
            self.assertEqual(r,dict(any_unopposed=order,all_leaders=order,majority=None,unanimous=None))
            self.assertIsNone(vote([order,None],[order,other])['all_leaders'])
            v = vote([order,order,other],[order,order,other])
            self.assertEqual(v,dict(any_unopposed=None,all_leaders=None,majority=order,unanimous=None))
            self.assertTrue(all(x==order for x in vote([order]*3,[order]*3).values()))

    def test_no_new_types(self):
        self.assertTrue(all(k is None for k in vote([None,None],['DA42','DA42']).values()))
        with self.assertRaises(ValueError):
            vote(['DA42','DA62'],['DA62','DA42'])
        for seeds in ([811],[811,811],[0,811]):
            with self.assertRaises(ValueError):
                verified(seeds)

    def test_filters_before_aggregation(self):
        inputs = {'1':[frame()],'2':[frame(call=False)]}
        original = deepcopy(inputs)
        data = decisions(inputs)
        self.assertEqual(inputs,original)
        self.assertEqual(data[0,1]['raw']['all_leaders'],'DA42')
        self.assertIsNone(data[0,1]['ramp3']['all_leaders'])
        inputs['2'][0]['observations'][0]['track'] = 3
        with self.assertRaises(ValueError):
            decisions(inputs)

    def test_associations_after_voting(self):
        data = decisions({'1':[frame()],'2':[frame(call=False)]})
        trial = dict(frames=[{},{}],key=('DA62','departure','red'),
                     links=[dict(frame=0,track=1,match='target',reference='DA62')],
                     counts={'target_missed':1,'secondary_missed':2})
        rows = {key:(c,y) for key,c,y in tally(trial,data)}
        c,y = rows['raw','all_leaders']
        self.assertEqual(y,['DA42',''])
        self.assertEqual((c['target_wrong'],c['target_missed'],c['secondary_missed']),(1,1,2))
        self.assertEqual(rows['raw','unanimous'][0]['target_abstain'],1)
        trial['links'].clear()
        with self.assertRaises(ValueError):
            list(tally(trial,data))
