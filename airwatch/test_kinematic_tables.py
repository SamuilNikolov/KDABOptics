"""Aggregate pairing checks, independent of the original recording cache."""
import csv
from itertools import product
import unittest

from .check_archive import METRICS
from .kinematic_trials import PATHS,VIEWS,PROFILES

ROOT = METRICS/'latency936'


def read(name):
    with (ROOT/name).open(encoding='utf8') as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        if not (0<=int(r['within5'])<=int(r['correct'])<=int(r['raw'])<=int(r['valid'])<=int(r['n'])
                and int(r['n'])==2*int(r['controls']) and 0<=int(r['covered'])<=int(r['valid'])
                and int(r['forward'])+int(r['backward'])==int(r['correct'])
                and int(r['correct'])+2*int(r['false'])<=int(r['n'])):
            raise ValueError('inconsistent trial counts')
    return rows


class TestKinematicTables(unittest.TestCase):
    def test_analytical(self):
        for name,n,models in [('kinematic128.csv',128,('bounded','velocity','kinematic')),
                              ('phase96.csv',96,('velocity','kinematic','phase'))]:
            data = read(name)
            modes = list(models)+[m+'_258' for m in models]
            table = {(r['path'],r['view'],r['profile'],r['mode'],r['rule']):r for r in data}
            self.assertEqual(len(data),len(table))
            self.assertEqual(set(table),set(product(PATHS,VIEWS,PROFILES,modes,('motion','image'))))
            for (p,v,t,m,k),r in table.items():
                self.assertEqual(int(r['controls']),n)
                for count in ('raw','false'):
                    self.assertLessEqual(int(r[count]),int(table[p,v,t,m,'motion'][count]))
                if not m.endswith('_258'):
                    loose = table[p,v,t,m+'_258',k]
                    self.assertEqual(r['valid'],loose['valid'])
                    self.assertGreaterEqual(int(r['covered']),int(loose['covered']))

    def test_clips(self):
        for name in ('kdab16.csv','capped16.csv'):
            data = read(name)
            for r in data:
                if r['dimension']!='all':
                    continue
                self.assertEqual(int(r['controls']),384)
                for dimension in ('type','phase','weather'):
                    partition = [v for v in data if v['dimension']==dimension and
                                 all(v[k]==r[k] for k in ('profile','mode','rule'))]
                    for key in ('controls','n','false','valid','correct','within5','identity_failed'):
                        self.assertEqual(sum(int(x[key]) for x in partition),int(r[key]))
                if r['mode']=='pooled':
                    other, = [a for a in data if a['mode']=='velocity' and a['dimension']=='all' and
                              a['profile']==r['profile'] and a['rule']==r['rule']]
                    for key in ('valid','raw','correct','covered','false','opposite'):
                        self.assertEqual(r[key],other[key])

    def test_timing_blocks(self):
        for batches in (1200,6000):
            self.check_blocks(batches)

    def check_blocks(self,batches):
        for r in read_timing(f'witness{batches}.csv'):
            self.assertEqual(int(r['controls']),3*batches)
            self.assertEqual(int(r['shifted']),12*batches)
            if r['rule']!='joint':
                continue
            pair, = [v for v in read_timing(f'paired{batches}.csv') if v['subset']=='all' and
                     v['clock']==r['clock'] and v['condition']==r['condition']]
            self.assertEqual(int(pair['blocks']),batches//120)
            for key in ('false','signed','within5'):
                denominator = int(r['controls' if key=='false' else 'shifted'])
                self.assertAlmostEqual(float(pair[key+'_pct']),100*int(r[key])/denominator,4)


def read_timing(name):
    with (ROOT/name).open(encoding='utf8') as f:
        return list(csv.DictReader(f))
