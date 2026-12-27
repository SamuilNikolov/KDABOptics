import unittest
from unittest.mock import patch

from .joint_fault_trials import SETS
from .state_screen import cutoffs,evidence,gates,summarize


def sample(d):
    x = dict(estimates=dict(raw=d),speed=40.,sigma=4.,learned=dict(huber=d))
    return dict(results=[x,x],verified=True,early=False,delay=3.)


class ScreenTests(unittest.TestCase):
    def test_fixed_and_calibrated_signs(self):
        x = sample(-38.)['results'][0]
        cut = {(0,m,p):v for m,v in evidence(x).items() for p in (.01,.05)}
        decision = gates(x,0,cut)
        self.assertTrue(decision['budget600'])
        self.assertFalse(decision['budget750'])
        self.assertFalse(decision['margin_1'])
        x['learned']['huber'] = 120.
        self.assertFalse(gates(x,0,cut)['robust_5'])
        with self.assertRaises(ValueError):
            evidence(dict(x,sigma=0.))

    def test_calibrate_on_maximum_preserve_silent(self):
        def data(n=100):
            for seed in range(n):
                for i in range(14):
                    yield dict(seed=seed,name='one',arms={'0':sample(seed+i) if seed else None})
        with patch.dict(SETS,tune=('train',0,100)),patch(
                'airwatch.state_screen.clips',return_value=['one']):
            cal = cutoffs(data())
            self.assertEqual(cal[0,'metre',.01],112.)
            self.assertEqual(cal[1,'metre',.05],108.)
            with self.assertRaises(ValueError):
                cutoffs(data(99))
            with self.assertRaises(ValueError):
                cutoffs(data(101))

    def test_release_counts_and_missing_pairs(self):
        def data(n=24):
            for seed in range(n):
                for i in range(28):
                    yield dict(seed=seed,name='one',case='clean',channel=str(i),direction='onset',
                               size=60.,arms={'0':sample(30.),'1':sample(60.),'-1':sample(60.)})
        cal = {(j,m,p):0. for j in range(2) for m in evidence(sample(60.)['results'][0])
               for p in (.05,.01)}
        with patch.dict(SETS,test=('test',0,24)),patch(
                'airwatch.state_screen.clips',return_value=['one']):
            r = next(x for x in summarize(data(),cal) if x['method']=='budget750')
            self.assertEqual((r['false'],r['paired'],r['wrong']),(0,672,672))
            self.assertEqual(r['within5_pct'],50.)
            self.assertEqual(r['within5_delta_pp'],0.)
            with self.assertRaises(ValueError):
                list(summarize(data(23),cal))
