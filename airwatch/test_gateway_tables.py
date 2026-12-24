"""Audit public summaries without the local recordings."""
import csv
from itertools import product
import unittest

from .check_archive import METRICS
from .gateway_bound_trials import SCENARIOS as BOUNDS,SHIFTS
from .gateway_trials import SCENARIOS,POLICIES
from .gateway_bounds import POLICIES as ORIG

ROOT = METRICS/'latency936'


def read(file):
    with (ROOT/file).open(encoding='utf8') as src:
        return list(csv.DictReader(src))


class TestGatewayTables(unittest.TestCase):
    def test_classification(self):
        records = read('gateway12.csv')
        table = {(r['condition'],r['profile'],r['method'],int(r['shift'])):r for r in records}
        self.assertEqual(len(records),len(table))
        self.assertEqual(set(table),set(product(SCENARIOS,POLICIES,('joint','bias'),SHIFTS[1:])))
        for (p,m,rule,s),r in table.items():
            self.assertEqual(int(r['n']),240)
            self.assertTrue(0<=int(r['within5'])<=int(r['signed'])<=int(r['raw'])<=240)
            self.assertLessEqual(int(r['as_time'])+int(r['as_distance']),240)
            self.assertEqual(r['false'],table[p,m,rule,25]['false'])
            for key in ('as_time','as_distance','early_clock','clock_delay_p50'):
                self.assertEqual(r[key],table[p,m,'joint',25][key])
                if p=='shared':
                    # Same reference tracks. The target must never influence the vote.
                    self.assertEqual(r[key],table['peers_only',m,rule,s][key])

    def test_bounds(self):
        extended = [*ORIG,*('async_'+k for k in ORIG)]
        for file,n,options in [('bounds16.csv',320,ORIG),('async16.csv',320,extended),
                                ('strict24.csv',480,[*extended,'strict_unknown'])]:
            records = read(file)
            table = {(r['condition'],r['policy'],r['rule'],int(r['shift'])):r for r in records}
            self.assertEqual(len(table),len(records))
            self.assertEqual(set(table),set(product(BOUNDS,options,('motion','image'),SHIFTS[1:])))
            for (p,mode,rule,s),r in table.items():
                self.assertEqual(int(r['n']),n)
                self.assertTrue(0<=int(r['covered'])<=int(r['evaluated'])<=int(r['clock'])<=n)
                self.assertTrue(0<=int(r['within5'])<=int(r['signed'])<=int(r['raw'])<=int(r['clock']))
                self.assertLessEqual(int(r['false'])+int(r['signed']),int(r['clock']))
                self.assertEqual(r['false'],table[p,mode,rule,25]['false'])
                if p in ('earlier','later'):
                    self.assertEqual(r['false'],table['all',mode,rule,s]['false'])
                for key in ('evaluated','covered','clock','width_p50'):
                    self.assertEqual(r[key],table[p,mode,'motion',s][key])
                if mode=='unknown':
                    for endpoint in ORIG:
                        self.assertGreaterEqual(int(r['covered']),int(table[p,endpoint,rule,s]['covered']))
