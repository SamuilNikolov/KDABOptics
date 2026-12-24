"""Audit published tables from aggregate files alone."""
import csv
from itertools import product
import unittest

from .check_archive import METRICS
from .receiver_clock import POLICIES
from .receiver_results import RULES
from .receiver_trials import CASES,ADDITIONAL


class ReceiverTables(unittest.TestCase):
    def test_conservation_and_pairing(self):
        specs = [('local18',180,CASES,POLICIES),
                 ('ingress36',360,CASES[:-2]+ADDITIONAL,
                  ('declared','embedded','arrival','ingress','consensus','strict'))]
        offsets = ('-2.0','0.0','2.0')
        for stem,n,cases,policies in specs:
            with (METRICS/'latency936'/'receiver'/(stem+'.csv')).open(encoding='utf8') as f:
                rows = list(csv.DictReader(f))
            lookup = {(r['case'],r['policy'],r['rule'],r['offset']):r for r in rows}
            self.assertEqual(len(lookup),len(rows))
            self.assertEqual(set(lookup),set(product(cases,policies,RULES,(*offsets,'all'))))
            for (case,policy,rule,offset),r in lookup.items():
                x = {k:int(v) for k,v in r.items() if v.isdecimal()}
                self.assertEqual(x['controls'],n if offset=='all' else n//3)
                self.assertEqual(x['n'],2*x['controls'])
                self.assertEqual(x['within5'],x['ahead']+x['behind'])
                self.assertLessEqual(x['signed']+2*x['false'],x['n'])
                self.assertTrue(x['within5']<=x['signed']<=x['raw']-x['wrong']<=x['n'])
                self.assertTrue(x['matched']<=x['used']<=x['packets']-x['withheld'])
                reference = lookup[case,'declared',rule,offset]
                for k in ('false','within5'):
                    denom = x['controls' if k=='false' else 'n']
                    delta = 100.*(x[k]-int(reference[k]))/denom
                    self.assertAlmostEqual(float(r[k+'_pp']),delta,delta=.000006)
                    self.assertGreaterEqual(float(r[k+'_se']),0.)
                for k in ('used','packets','matched','withheld','error_ms','wait_ms'):
                    self.assertEqual(r[k],lookup[case,policy,'motion',offset][k])
                if offset=='all':
                    for k in ('false','raw','wrong','signed','within5','ahead','behind',
                              'packets','used','matched','withheld'):
                        self.assertEqual(x[k],sum(int(lookup[case,policy,rule,o][k]) for o in offsets))
