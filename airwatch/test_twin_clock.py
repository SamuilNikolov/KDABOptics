import unittest
from math import nan

from .freshness_trials import draw
from .position_bridge import dispatch as baseline
from .position_join import Observation
from .twin_clock import MODES,Receipts,dispatch
from .twin_results import counts,paired_delta
from .twin_trials import CASES,paired


class TwinTests(unittest.TestCase):
    def test_out_of_order_receipts_and_old_data(self):
        clock = Receipts('earliest')
        late = Observation(1.,token=17)
        early = Observation(.6,token=17)
        clock.observe(1.1,0,late)
        self.assertEqual(clock.choose(1.15,17),late)
        self.assertIsNone(clock.choose(1.16,12))
        clock.observe(1.2,1,early)
        self.assertEqual(clock.choose(1.3,17),early)
        self.assertIsNone(clock.choose(7.2,17))
        with self.assertRaises(ValueError):
            clock.observe(7.1,0,Observation(7.,token=12))
        with self.assertRaises(ValueError):
            clock.observe(7.4,0,Observation(8.,token=12))
        with self.assertRaises(ValueError):
            clock.choose(nan,12)

    def test_late_and_missing_preference_expires(self):
        for mode in MODES:
            clock = Receipts(mode)
            clock.observe(1.,0,Observation(.8,token=4))
            clock.observe(1.1,1,Observation(.4,token=4))
            clock.observe(1.9,0,Observation(1.8,token=5))
            self.assertEqual(clock.choose(2.,5) is None,mode in ('paired','prefer','b'))
            self.assertEqual(clock.choose(4.,5) is None,mode in ('paired','b'))

    def test_same_primary_and_distinct_secondary(self):
        name,seed = 'cross_37_800',794009
        scene = draw(name,seed,None,None)
        track = {}
        for case,_,_,events,_ in paired(scene,name,seed):
            primary = [(t,k//2,i,o) for t,k,i,o in events if k!=1]
            legacy,_,direct,_ = baseline(scene,primary,'key_carry')
            self.assertEqual(dispatch(scene,events,'a'),(legacy,len(direct)))
            track[case] = legacy
            for mode in MODES:
                seq,n = dispatch(scene,events,mode)
                self.assertLessEqual(n,len(seq))
                self.assertTrue(all(t<=arrival for t,arrival in seq.values()))
                if mode=='direct':
                    self.assertEqual(n,len(seq))
        self.assertEqual(set(track),set(CASES))
        for case in ('sparse','slow','offset','echo','outage'):
            self.assertEqual(track[case],track['queue'])

    def test_endpoint_criteria(self):
        arms = {'0':None,'1':[False,True,4.,20.,31.],'-1':[False,True,6.,-30.,-26.]}
        row = dict(n=9,direct=8,arms=arms)
        self.assertEqual(counts(row)['within6'],2)
        self.assertEqual(counts(row)['paired_later'],1)
        arms['0'] = arms['1']
        self.assertEqual(counts(row)['paired_first'],0)
        arms['1'][0] = True
        self.assertEqual(counts(row)['first'],1)
        arms['-1'][3] = 10.
        self.assertEqual(counts(row)['later'],0)

    def test_clustered_comparisons(self):
        self.assertEqual(paired_delta({0:2,1:3},{0:0,1:1},20),(10.,0.))
        self.assertEqual(paired_delta({0:0,1:3},{0:0,1:1},20),(5.,5.))
        with self.assertRaises(ValueError):
            paired_delta({0:0,1:1},{2:0,1:1},20)
