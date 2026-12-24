"""Public aggregate integrity checks that require no recording cache."""
import csv
from itertools import product
import unittest

from .check_archive import METRICS
from .image_support import METHODS as IMAGES
from .latency_bank import SHIFTS
from .peer_trials import CONDITIONS,METHODS,SCORES

BASE = METRICS/'latency936'


def records(name,keys,axes):
    with (BASE/name).open(encoding='utf8') as f:
        rows = list(csv.DictReader(f))
    lookup = {tuple(r[k] for k in keys):r for r in rows}
    if len(rows)!=len(lookup) or set(lookup)!=set(product(*axes)):
        raise ValueError('wrong aggregate coverage')
    return lookup


class TestPublishedTables(unittest.TestCase):
    def test_frozen_validation(self):
        from .image_figure import table
        data = table()
        for (p,m,s),r in data.items():
            self.assertEqual(r['control'],data[p,m,25]['control'])
            if m=='motion':
                self.assertEqual(int(r['selective5']),0)
            if m=='level':
                self.assertEqual(float(r['delta_mcse_pp']),0.)

    def test_peer(self):
        shifts = list(map(str,SHIFTS[1:]))
        data = records('peer8.csv',('condition','profile','method','shift'),
                       (CONDITIONS,METHODS,SCORES,shifts))
        for (p,m,rule,s),r in data.items():
            n = int(r['n'])
            self.assertEqual(n,160)
            self.assertTrue(0<=int(r['within5'])<=int(r['signed'])<=int(r['raw'])<=n)
            self.assertTrue(int(r['signed'])+int(r['false'])<=n)
            self.assertTrue(0<=int(r['votes2'])<=int(r['post']))
            self.assertEqual(r['false'],data[p,m,rule,'25']['false'])
            if m in ('native','declared'):
                # Without correction, only the target's reports matter.
                target = CONDITIONS[p][0]
                ref = data[target,m,rule,s]
                self.assertEqual({k:v for k,v in r.items() if k!='condition'},
                                 {k:v for k,v in ref.items() if k!='condition'})

    def test_bearings(self):
        shifts = list(map(str,SHIFTS[1:]))
        data = records('image16.csv',('profile','method','shift'),
                       (('ordinary','hidden'),IMAGES,shifts))
        for (p,m,s),r in data.items():
            self.assertEqual(int(r['n']),384)
            self.assertEqual(r['control'],data[p,m,'25']['control'])
            q = int(r['selective'])
            self.assertTrue(0<=int(r['selective5'])<=q<=int(r['correct'])<=int(r['raw'])<=384)
            self.assertTrue(int(r['selective5'])<=int(r['within5'])<=int(r['correct']))
            self.assertLessEqual(q+int(r['matched']),384)
            self.assertLessEqual(int(r['control'])+int(r['correct']),384)
            if m=='motion':
                self.assertEqual(r['matched'],r['raw'])
                self.assertEqual(q,0)
