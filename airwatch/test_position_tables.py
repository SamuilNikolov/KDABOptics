"""Reconcile timing matches, control outcomes and paired estimates."""
import csv
from itertools import product
import unittest

from .check_archive import METRICS
from .position_trials import METHODS,PROFILES,STRATEGIES,MODES


class TestPositionTables(unittest.TestCase):
    def test_counts(self):
        for name,strategies,total in [('join36',STRATEGIES,360),('bridge72',('declared',*MODES),720)]:
            with (METRICS/'latency936'/'position'/(name+'.csv')).open(encoding='utf8') as f:
                data = list(csv.DictReader(f))
            index = {(r['case'],r['mode'],r['method']):r for r in data}
            self.assertEqual(len(data),len(index))
            self.assertEqual(set(index),set(product(PROFILES,strategies,METHODS)))
            for (case,mode,method),r in index.items():
                original = index[case,'declared',method]
                self.assertEqual(r['reports'],original['reports'])
                self.assertEqual(int(r['n']),2*total)
                self.assertEqual(int(r['controls']),total)
                self.assertEqual(int(r['within5']),int(r['ahead'])+int(r['behind']))
                self.assertLessEqual(int(r['within5']),int(r['signed']))
                self.assertLessEqual(int(r['signed'])+2*int(r['false']),2*total)
                self.assertLessEqual(int(r['signed'])+int(r['bad_link']),int(r['raw']))
                self.assertLessEqual(int(r['raw']),2*total)
                direct = int(r.get('direct',r['used']))
                self.assertTrue(0<=int(r['wrong'] or 0)<=direct<=int(r['used'])<=int(r['reports']))
                if mode.startswith('key'):
                    self.assertEqual(r['wrong'],'0')
                if mode=='declared':
                    self.assertEqual(r['wrong'],'')
                if 'wait_ms' in r:
                    self.assertTrue(0.<=float(r['wait_ms'])<=1450.)
                    if not mode.endswith('_confirm'):
                        self.assertEqual(float(r['wait_ms']),0.)
                for key in ('reports','used','wrong','mae_ms','ambiguous','same'):
                    self.assertEqual(r[key],index[case,mode,'level'][key])
                for key in ('false','within5'):
                    delta = 100.*(int(r[key])-int(original[key]))/(total if key=='false' else 2*total)
                    self.assertAlmostEqual(float(r[key+'_pp']),delta,delta=.000006)
                    self.assertGreaterEqual(float(r[key+'_se']),0.)

    def test_auxiliary_skew_does_not_leak_into_keyed_policies(self):
        for name in ('join36','bridge72'):
            with (METRICS/'latency936'/'position'/(name+'.csv')).open(encoding='utf8') as f:
                rows = list(csv.DictReader(f))
            for row in rows:
                if row['case']=='step' and row['mode'].startswith(('key','bits','declared','nearest')):
                    self.assertIn(dict(row,case='skew'),rows)
