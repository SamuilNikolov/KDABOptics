from copy import deepcopy
import unittest

import numpy as np

from .clock_recorded import INDEX,CASES,DURATIONS,attribution,recorded_feed,score
from .recorded_clock_campaign import validate


class RecordedTests(unittest.TestCase):
    def test_mixed_timing_only_after_onset(self):
        t = np.arange(80)/5.
        p = np.stack((100.+25.*t,20.*t,0.*t),axis=1)
        state = (t,t,p,p-[5.,4.,0.],None,None,0.,None)
        before = p.copy()
        feed,change = recorded_feed(state,'mixed',-1)
        np.testing.assert_array_equal(before,p)
        self.assertTrue(np.all(change[:35]==0.))
        np.testing.assert_allclose(change[35:],np.tile([-5.,-29.,0.],(45,1)))
        np.testing.assert_allclose(feed.points['A'],p+change,atol=1.e-6)

    def test_entire_window_requires_attribution(self):
        links = {(i,2.):'verified' for i in range(INDEX+1)}
        links[INDEX-30,2.] = 'wrong'
        self.assertEqual(attribution(links,31),'wrong')
        self.assertEqual(attribution(links,30),'verified')
        rows = []
        for c in CASES:
            for d in DURATIONS:
                end = dict(samples=int(5*d)+1,from_s=14.64-d,status='ready')
                solutions = {b:dict(status='conditional',enu_m=[0,0,10],interval_s=[-b,b],
                                     position_score=5.,shift_excludes_zero=False) for b in (0.,.25)}
                rows.extend(score(c,1,d,end,solutions,links,0.,15.67))
        validate({},rows)
        for r in rows:
            self.assertEqual(r['valid'],r['duration']==4.)
            if r['duration']==6.:
                self.assertTrue(r['alert'])
                self.assertIsNone(r['error_m'])
        for k,v in [('valid',False),('cover',False),('decision_s',20.),('error_m',None)]:
            bad = deepcopy(rows)
            bad[0][k] = v
            with self.subTest(k=k),self.assertRaises(ValueError):
                validate({},bad)
