"""Synthetic optical interventions and counterexamples to naive camera agreement."""
import csv
from itertools import product
import json
from pathlib import Path
import unittest

from .check_archive import METRICS
from .freshness import Fix
from .freshness_trials import draw
from .ray_change import GATES,LEVELS,check,leverage
from .ray_trials import CASES,SIZES,outcome,report,trial
from .receiver_stream import ReceiverJoin,example,inspect_rays


def history(readings):
    key = (10,'epoch',(0.,0.,0.)),1.
    return [(Fix(i,i,(1000.,0.,0.),.3,(0.,50.,0.)),key,v) for i,v in enumerate(readings)]


class TestRayChange(unittest.TestCase):
    def test_projected_gain_sign_and_background(self):
        for d in (25.,-25.):
            series = history([2.,2.,2.,d+2.,d+2.,-5.*d])
            result = check(series,3,d)
            self.assertEqual(result['change_gain_m'],abs(d))
            self.assertEqual(result['optical_m'],d)
            self.assertLess(check(series,3,-d)['ray_gain_m'],0.)
            same = check(history([d]*6),3,d)
            self.assertGreater(same['ray_gain_m'],0.)
            self.assertLess(same['change_gain_m'],0.)

    def test_radial_gap_and_wrong_association_abstain(self):
        series = history([0.,0.,0.,25.,25.,25.])
        for index in (1,3,5):
            bad = series.copy()
            f,k,v = series[index]
            bad[index] = f,k,None
            self.assertFalse(check(bad,3,25.))
            bad[index] = f,None,v
            self.assertFalse(check(bad,3,25.))
        self.assertEqual(leverage(series[0][0],(0.,0.,0.)),1.)
        radial = Fix(1.,1.,(0.,500.,0.),.3,(0.,50.,0.))
        self.assertFalse(check([(radial,k,v) for f,k,v in series],3,25.))

    def test_stream_is_causal_and_preserves_original_rule(self):
        for label in ('airbus','diamond'):
            tape = example(label,'combined')
            def run(events):
                return list(inspect_rays('DEMO',ReceiverJoin('DEMO').run(events)))
            full = run(tape)
            prefix = run(tape[:len(tape)*3//4])
            self.assertEqual(prefix,full[:len(prefix)])
            json.dumps(full,allow_nan=False)
            for r in full:
                methods = r['candidates'].get('4.4',{})
                self.assertEqual('level' in methods,r['image_checked'])
                if 'fusion' in methods:
                    self.assertLessEqual(abs(methods['fusion']-methods['motion']),2.)
        self.assertTrue(any('difference' in r['candidates'].get('4.4',{}) for r in full))

    def test_intervention_changes_only_bearings(self):
        name = 'cross_40_750'
        seed = 36
        scene = draw(name,seed,Path('.'),None)
        entries = list(trial(scene,name,seed))
        self.assertEqual(set(r['case'] for r in entries),set(CASES))
        self.assertEqual(entries,list(trial(scene,name,seed)))
        with self.assertRaises(ValueError):
            list(report([],seed,9))

    def test_paired_scoring(self):
        def hit(d):
            return {'k':[False,True,d,4.]}
        arms = {'0':[{},{}],'25':[hit(25),hit(25)],'-25':[hit(-26),{}]}
        scores,errors,times = outcome(arms,25,'k')
        self.assertEqual((scores['within5'],scores['matched'],scores['selective5']),(2,1,1))
        self.assertEqual((errors,times),([0,1],[4.,4.]))
        arms['0'][0] = hit(25)
        self.assertEqual(outcome(arms,25,'k')[0]['signed'],0)

    def test_all_published_strata(self):
        for label,n in [('ray36',120),('ray108',360)]:
            path = METRICS/'latency936'/'receiver'/(label+'.csv')
            with path.open(encoding='utf8') as f:
                rows = list(csv.DictReader(f))
            index = {(r['case'],int(r['size']),float(r['z']),r['gate']):r for r in rows}
            self.assertEqual(len(rows),len(index))
            self.assertEqual(set(index),set(product(CASES,SIZES,LEVELS,GATES)))
            if label=='ray108':
                with (path.parent/'views108.csv').open(encoding='utf8') as f:
                    views = list(csv.DictReader(f))
                self.assertEqual(len(views),30)
                for gate in ('motion','level','difference'):
                    grouped = [x for x in views if x['gate']==gate]
                    self.assertEqual(len(set(x['clip'] for x in grouped)),10)
                    for k in ('controls','n','false','within5','matched','selective5','raw','signed'):
                        pooled = int(index['step',25,4.4,gate][k])
                        self.assertEqual(pooled,sum(int(x[k]) for x in grouped))
            for (case,size,z,gate),r in index.items():
                self.assertEqual((int(r['controls']),int(r['n'])),(n,2*n))
                self.assertEqual(int(r['ahead'])+int(r['behind']),int(r['within5']))
                self.assertLessEqual(int(r['selective5']),int(r['within5']))
                self.assertLessEqual(int(r['selective5'])+int(r['matched']),2*n)
                self.assertLessEqual(int(r['signed'])+2*int(r['false']),2*n)
                if gate=='motion':
                    self.assertEqual(r['raw'],r['matched'])
                    self.assertEqual(r['selective5'],'0')
                if gate=='fusion':
                    for k in ('matched','false','raw','wrong','signed'):
                        self.assertEqual(r[k],index[case,size,z,'difference'][k])
                baseline = index[case,size,4.4,'level']
                for k in ('matched','false','within5','selective5'):
                    delta = 100*(int(r[k])-int(baseline[k]))/(n if k=='false' else 2*n)
                    self.assertAlmostEqual(float(r[k+'_pp']),delta,delta=.000006)
