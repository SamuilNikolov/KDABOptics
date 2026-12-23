import unittest

import numpy as np

from .rate_campaign import CASES,WINDOWS,schedule,validate
from .rate_report import pair,summarize
from .rate_trial import score


def fixture():
    t = 7.+np.arange(45)*.2
    for case in CASES:
        d = float(case[4:]) if case.startswith('side') else 0.
        truth = np.tile([d,0.],(45,1))
        for w in WINDOWS:
            labels = {(i,w):'verified' for i in range(len(t))}
            events = [(i,'reported',float(stamp+w/2),truth[i],d if i>=2 else None)
                      for i,stamp in enumerate(t)]
            for r in score(t,7.,16.,truth,labels,w,events):
                yield dict(case=case,**r)


class RateCampaign(unittest.TestCase):
    def setUp(self):
        self.spec = dict(seed=0,clip='WX_Light_landing_DA62',noise=True)
        self.rows = list(fixture())

    def test_inventory(self):
        plan = dict(repeats=12,clean_seeds=[0,1],clips=range(24))
        items = list(schedule(plan))
        self.assertEqual(len(items),336)
        self.assertEqual(sum(s['noise'] for s in items),288)
        self.assertEqual(len({tuple(s.values()) for s in items}),336)

    def test_pairing(self):
        validate(self.spec,self.rows)
        results = [r for r in summarize(pair(self.spec,self.rows))
                   if r['scope']=='all' and r['window_s']==1. and r['threshold_mps']==2.
                   and r['case']=='side5']
        self.assertEqual(len(results),2)
        by_scale = {r['scale']:r for r in results}
        hit = by_scale['reported']
        self.assertEqual((hit['paired'],hit['paired_1mps'],hit['correct_sign']),(1,1,1))
        self.assertAlmostEqual(hit['settled_s_p50'],.9)
        miss = by_scale['span']
        self.assertEqual((miss['withheld'],miss['quiet_usable'],miss['no_votes']),(45,0,1))

    def test_control_alarm_removes_credit(self):
        for r in self.rows:
            if r['case']=='nominal' and r['scale']=='reported':
                r.update(first_s=2.,verified_s=2.,settled_s=2.)
        validate(self.spec,self.rows)
        for r in summarize(pair(self.spec,self.rows)):
            if r['case']=='side5' and r['scale']=='reported':
                self.assertEqual((r['alerts'],r['quiet_usable'],r['paired']),(1,0,0))

    def test_changed_history_or_geometry(self):
        for field,value in [('early',True),('expected_p50',1.),('first_s',.01),('lag_p50',.02),
                           ('withheld',1),('votes',46),('error_p50',2.)]:
            with self.subTest(field=field),self.assertRaises(ValueError):
                validate(self.spec,[dict(self.rows[0],**{field:value}),*self.rows[1:]])
