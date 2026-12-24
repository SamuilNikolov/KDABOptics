"""Check the paired camera comparison directly from its public aggregates."""
import csv
from itertools import product
import unittest

from .ray_path import METHODS
from .ray_path_eval import COUNTS,PAIRED
from .ray_path_model import DEFAULT
from .ray_path_stress import FAULTS
from .ray_trials import CASES,SIZES


def table(name):
    with DEFAULT.with_name(name+'.csv').open(encoding='utf8') as f:
        rows = list(csv.DictReader(f))
    lookup = {(r['split'],r['case'],int(r['size']),r['aircraft'],r['method']):r for r in rows}
    if len(rows)!=len(lookup):
        raise ValueError('duplicate row')
    return lookup


class TestRayPathTables(unittest.TestCase):
    def test_conservation(self):
        for dataset in ('replication','calibration','stress'):
            df = table(dataset)
            for (role,case,size,aircraft,method),r in df.items():
                vals = {k:int(r[k]) for k in (*COUNTS,'n','controls')}
                self.assertEqual(vals['n'],2*vals['controls'])
                self.assertLessEqual(vals['signed']+2*vals['false'],vals['n'])
                self.assertEqual(vals['within5'],vals['ahead']+vals['behind'])
                self.assertTrue(vals['selective5']<=vals['within5']<=vals['signed']<=vals['raw']-vals['wrong'])
                self.assertTrue(max(vals['step'],vals['ramp'])<=vals['either']<=vals['step']+vals['ramp'])
                self.assertLessEqual(vals['selective5']+vals['either'],vals['n'])
                ref = df[role,case,size,aircraft,'level']
                for k in PAIRED:
                    delta = 100.*(vals[k]-int(ref[k]))/vals['controls' if k=='false' else 'n']
                    self.assertAlmostEqual(float(r[k+'_pp']),delta,delta=.000006)
                    self.assertGreaterEqual(float(r[k+'_se']),0.)
                if aircraft=='all' and role in ('all','stress'):
                    for k in ('controls','n',*COUNTS):
                        self.assertEqual(vals[k],sum(int(df[role,case,size,t,method][k])
                                                    for t in ('A320neo','DA62')))
                        if role=='all':
                            self.assertEqual(vals[k],sum(int(df[s,case,size,aircraft,method][k])
                                                        for s in ('test','repeat')))

    def test_grid(self):
        types = ['all','A320neo','DA62']
        expected = set(product(['all'],CASES,SIZES,types,METHODS))
        expected.update(product(['test','repeat'],CASES,SIZES,['all'],METHODS))
        self.assertEqual(set(table('replication')),expected)
        self.assertEqual(set(table('stress')),set(product(['stress'],FAULTS,[25],types,METHODS)))
        calibration = table('calibration')
        self.assertEqual(set(calibration),set(product(['calibrate'],CASES,SIZES,['all'],METHODS)))
        for model in ('logistic','paired'):
            rows = [r for r in calibration.values() if r['method']==model]
            tries = sum(2*int(r['n']) for r in rows)
            fired = sum(int(r['step'])+int(r['ramp']) for r in rows)
            self.assertLessEqual(fired,tries//20)
            self.assertGreater(fired,0)
