from itertools import product
import unittest

from .check_historical import PROFILES,reconcile
from .historical_report import panels,identifier,evaluate,earlier
from .test_block_camera import silent,event


class HistorySummary(unittest.TestCase):
    def test_full_reference_grid_and_loss_of_recency(self):
        clips = [f'WX_{weather}_{phase}_{actor}' for weather,phase,actor in product(
            ['Heavy','ReserveLight','ReserveSquall'],['departure','landing'],
            ['C172P','DA42','DA62','A320neo','B739']) if weather!='Heavy' or actor.startswith('DA')]
        source = silent()
        data = {c:dict(first=None,early=False,ready=True) for c in source}
        before = {c:dict(state='silent') for c in source}
        shots = []
        refs,refits = {},{}
        for c,p,i in product(clips,PROFILES,range(12)):
            s = dict(clip=c,seed=i,profile=p)
            refs[identifier(s)] = source
            refits[identifier(s)] = before
            shots.append((s,data))
        data['side25']['first'] = dict(event(),age=2.2,count=4,competition=.2,provisional=True,
            support='history_only',refit=dict(error=2.,aligned=True))
        table = list(panels(shots,refs,refits))
        original = [dict(scope=r['scope'],case=r['case'],profile=r['profile'],method='robust45',
                         raw=0,wrong=0,unknown=0,checked=0,accurate=0) for r in table]
        fits = [dict(method='linked',axis=c,profile=p,accurate=0) for c,p in product(source,PROFILES)]
        self.assertEqual(reconcile(table,clips,original,fits),28512)
        test = next(r for r in table if r['method']=='recent' and r['case']=='side25')
        self.assertEqual(test['retained'],0)
        test['restored'] = 1
        with self.assertRaises(ValueError):
            reconcile(table,clips,original,fits)

    def test_wrong_attribution_cannot_score(self):
        prior = earlier(silent(),{'side50':dict(state='silent')},'side50')
        response = dict(event(),age=.5,count=3,competition=.4,provisional=True,quality='wrong',
                        support='competing',refit=dict(error=.1,aligned=True))
        pair = dict(noisy=dict(early=False,ready=True,first=None),
                    side50=dict(early=False,ready=True,first=response))
        row,stats = evaluate(pair,prior,'side50','recent')
        self.assertIsNone(stats)
        self.assertTrue(row['kept_wrong'])
        self.assertFalse(row['accurate'])
