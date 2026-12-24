"""Public aggregate consistency checks that do not require the recording cache."""
import csv
from itertools import product
import unittest

from .check_archive import METRICS
from .late_clock import FIXED,HOLDS
from .late_pairs import CONDITIONS,METRICS as FIELDS,MODES
from .late_trials import PROFILES


def read(filename):
    with (METRICS/'latency936'/filename).open(encoding='utf8') as f:
        return list(csv.DictReader(f))


class TestLateTables(unittest.TestCase):
    def check_table(self,name,profiles,modes,count):
        rows = read(name)
        index = {(r['condition'],r['profile'],r['method'],int(r['shift'])):r for r in rows}
        expected = product(profiles,modes,('bias','joint','guard_image'),(10,-10,25,-25,40,-40,65,-65))
        self.assertEqual(len(index),len(rows))
        self.assertEqual(set(index),set(expected))
        total = int(rows[0]['packets'])
        for (p,m,method,s),r in index.items():
            n = int(r['n'])
            self.assertEqual(n,24*count if abs(s)==25 else 8*count)
            self.assertEqual(int(r['packets']),total)
            self.assertTrue(0<=int(r['matched'])<=total)
            self.assertTrue(0<=int(r['emitted'])<=total)
            self.assertTrue(0<=int(r['within5'])<=int(r['signed'])<=int(r['raw'])<=n)
            self.assertLessEqual(int(r['signed'])+int(r['false']),n)
            self.assertEqual(r['false'],index[p,m,method,-s]['false'])
            self.assertEqual(float(r['hold_s']),HOLDS[m])
            if 'mean_hold_ms' in r:
                self.assertTrue(0<=float(r['mean_hold_ms'])<=HOLDS[m]*1000.)
                if m in FIXED:
                    self.assertAlmostEqual(float(r['mean_hold_ms']),HOLDS[m]*1000.)
            for field in ('emitted','matched','epoch_mae_ms'):
                self.assertEqual(r[field],index[p,m,'joint',25][field])

    def test_fixed(self):
        self.check_table('late9.csv',PROFILES,FIXED,9)

    def test_eager(self):
        self.check_table('eager18.csv',('step','recovery','noisy','sparse','mispaired','shared','reference_jump'),
                         ('smooth_wait','filter_wait','eager','eager_long','hybrid'),18)

    def test_paired(self):
        rows = read('late_pairs27.csv')
        index = {(r['condition'],r['policy'],r['method'],r['metric']):r for r in rows}
        self.assertEqual(set(index),set(product(CONDITIONS,MODES,('bias','joint'),FIELDS)))
        self.assertEqual(len(index),len(rows))
        for (p,m,method,k),r in index.items():
            n = 24*27*(2 if k in ('signed','within5') else 1)
            self.assertEqual(int(r['n']),n)
            self.assertAlmostEqual(float(r['percent']),100.*int(r['hits'])/n,delta=1.e-5)
            delta = int(r['hits'])-int(index[p,MODES[0],method,k]['hits'])
            self.assertAlmostEqual(float(r['vs_smooth_pp']),100.*delta/n,delta=1.e-5)
            self.assertTrue(float(r['paired_se_pp'])>=0.)
            if m==MODES[0]:
                self.assertEqual(float(r['paired_se_pp']),0.)
            if k=='within5':
                self.assertEqual(sum(int(index[p,m,method,side]['hits']) for side in ('ahead5','behind5')),
                                 int(r['hits']))
