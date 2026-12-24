from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np

from .epoch_bias import reader
from .epoch_demo import load,events
from .freshness_trials import draw
from .image_support import ImageMonitor,METHODS
from .image_trials import perturb,trial,evaluate
from .image_validation import (SIZES,GATES,PROFILES,METRICS,run_clip,summary,write)


class TestCameraEvidence(unittest.TestCase):
    def test_validation_schedule(self):
        name = 'cross_40_750'
        scene = draw(name,22,Path('.'),None)
        records = list(run_clip(scene,name,22))
        expected = {(p,s*sign,m) for p in PROFILES for s in SIZES
                    for sign in (-1,1) for m in GATES}
        self.assertEqual({(p,s,r['method']) for p,s,r in records},expected)
        self.assertEqual(len(records),len(expected))
        for p,s,r in records:
            self.assertLessEqual(r['selective5'],r['within5'])
            self.assertLessEqual(r['selective5'],r['selective'])
            if r['method']=='motion':
                self.assertFalse(r['selective'])

    def test_validation_summary(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for seed in (1,2):
                rows = []
                for p in PROFILES:
                    for s in SIZES:
                        for sign in (-1,1):
                            for m in GATES:
                                values = dict.fromkeys(METRICS,0)
                                if m=='scaled':
                                    values.update(selective5=seed,within5=seed,selective=seed,correct=seed)
                                rows.append(dict(seed=seed,profile=p,shift=s*sign,method=m,n=24,**values))
                write(folder/f'{seed}.csv',rows)
            result = next(r for r in summary(folder,1,2) if r['method']=='scaled')
            self.assertEqual(result['controls'],48)
            self.assertEqual(result['shifted'],96)
            self.assertEqual(result['delta_vs_level_pp'],6.25)
            self.assertAlmostEqual(result['delta_mcse_pp'],2.0833)
            write(folder/'3.csv',rows[:-1])
            with self.assertRaises(ValueError):
                list(summary(folder,1,3))

    def test_original_support_parity(self):
        item = load('diamond')
        for condition in ('shift','hidden','clean'):
            tape = events(item,condition)
            baseline = list(reader('DEMO').run(tape))
            stream = reader('DEMO')
            stream.monitor = ImageMonitor()
            actual = list(stream.run(tape))
            for row in actual:
                self.assertEqual(row['support'].get('level',False),row['image_checked'])
                self.assertEqual(row['support'].get('motion',False),row['bias_checked'])
                row.pop('support')
            self.assertEqual(baseline,actual)

    def test_counterfactual(self):
        scene = draw('cross_40_750',12,Path('.'),None)
        alt = perturb(scene,7.,25.)
        self.assertEqual(len(alt),len(scene[5]))
        for (t,a),(s,b) in zip(scene[5],alt):
            self.assertEqual(t,s)
            self.assertEqual(a['t'],b['t'])
            if a['t']<7.:
                self.assertIs(a,b)
            else:
                oa,ob = a['observations'][0],b['observations'][0]
                self.assertEqual(oa['track'],ob['track'])
                self.assertAlmostEqual(np.linalg.norm(ob['ray_enu']),1.)
                self.assertGreater(ob['ray_enu'][0],oa['ray_enu'][0])
        self.assertEqual(alt,perturb((*scene[:3],None,None,*scene[5:]),7.,25.))

    def test_no_motion_dependence(self):
        name = 'cross_40_750'
        scene = draw(name,56,Path('.'),None)
        data = list(trial(scene,56,name))
        self.assertEqual(len(data),len(METHODS)*2*4)
        self.assertTrue(all(r['matched']==r['raw'] and not r['selective']
                            for p,s,r in data if r['method']=='motion'))
        self.assertTrue(any(r['selective'] for p,s,r in data if p=='ordinary'))

    def test_score_independence(self):
        positive = {'level':(3.,False,True,26.)}
        negative = {'level':(4.,False,True,-20.)}
        def result(control,original,paired):
            return next(r for r in evaluate(control,original,paired,25) if r['method']=='level')
        row = result({},positive,negative)
        self.assertTrue(row['within5'])
        self.assertFalse(row['selective5'])
        self.assertTrue(result({},positive,{})['selective5'])
        self.assertFalse(result(negative,positive,{})['correct'])
        self.assertFalse(result({},negative,{})['correct'])
