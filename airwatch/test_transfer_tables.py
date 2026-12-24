"""Public coverage and denominator audits for the held-aircraft experiment."""
from itertools import product
import unittest

from .check_archive import METRICS,rows
from .latency_bank import PROFILES
from .transfer_data import STRESS,HELD,CASES
from .transfer_eval import BASELINES
from .transfer_replication import REPEAT,RECUT

ROOT = METRICS/'latency936'/'transfer'


class TestTransferTables(unittest.TestCase):
    def test_training_and_challenge(self):
        methods = set(BASELINES)|{'motion','motion_image','ridge_image','fusion_image',
                                  'fixed32_image','mixed_image','continuous_image'}
        for file,conditions,sizes,n in [('held',PROFILES,(25,50),480),('challenge',CASES,(15,35,55,65),160)]:
            table = rows(ROOT/(file+'.csv'))
            self.assertEqual({(r['profile'],int(r['size']),r['method']) for r in table},
                             set(product(conditions,sizes,methods)))
            self.assertEqual(len(table),len(conditions)*len(sizes)*len(methods))
            self.assertTrue(all(int(r['controls'])==n for r in table))

    def test_first_response(self):
        for file in ('held','challenge','replication'):
            for r in rows(ROOT/(file+'.csv')):
                n = int(r['n'])
                self.assertEqual(2*int(r['controls']),n)
                self.assertLessEqual(2*int(r['false'])+int(r['signed']),n)
                self.assertTrue(0<=int(r['within5'])<=int(r['signed'])<=int(r['raw'])<=n)
                self.assertEqual(int(r['ahead5'])+int(r['behind5']),int(r['adjusted5']))
                self.assertLessEqual(int(r['adjusted5']),int(r['signed']))
                self.assertLessEqual(int(r['wrong_link'])+int(r['signed']),int(r['raw']))
                gain = 100.*(int(r['adjusted5'])-int(r['within5']))/n
                self.assertAlmostEqual(gain,float(r['correction_pp']),delta=1.e-5)
                self.assertGreaterEqual(float(r['correction_se']),0.)

    def test_validation(self):
        table = rows(ROOT/'validation.csv')
        keys = {(r['method'],r['aircraft'],r['profile']):r for r in table}
        names = ('fusion','continuous','mixed','balanced','reflected')
        self.assertEqual(set(keys),set(product(names,('both',*HELD),STRESS)))
        self.assertEqual(len(keys),len(table))
        for (m,a,p),r in keys.items():
            self.assertEqual(int(r['controls'])*4,int(r['n']))
            self.assertTrue(0<=int(r['covered_raw'])<=int(r['covered'])<=int(r['responses']))
            self.assertLessEqual(int(r['supported5']),int(r['adjusted5']))
            self.assertLessEqual(int(r['missed_groups']),int(r['groups']))
            self.assertEqual(r['pad'],keys[m,'both','ordinary']['pad'])
            if a=='both':
                self.assertEqual(int(r['n']),1280)
                for k in ('n','controls','false','signed','adjusted5','covered','responses','missed_groups'):
                    self.assertEqual(int(r[k]),sum(int(keys[m,h,p][k]) for h in HELD))

    def test_new_replay(self):
        self.assertLessEqual(sum(REPEAT),RECUT[0])
        table = rows(ROOT/'replication.csv')
        self.assertEqual(len(table),140)
        for r in table:
            self.assertEqual(int(r['controls']),480 if int(r['size']) in (25,50) else 240)
            if r['method']=='continuous_image':
                self.assertEqual(float(r['vs_continuous_image_pp']),0.)
                self.assertEqual(float(r['vs_continuous_image_se']),0.)
