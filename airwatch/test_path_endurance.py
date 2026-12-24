"""Long-run episode counting and integrity checks."""
import csv
from itertools import product
import unittest

from flight import Fleet
from .freshness_trials import signature
from .path_endurance import CASES,START,scenarios,screen
from .path_endurance_report import validate,SCREENS
from .ray_path_model import DEFAULT,Models


class TestPathEndurance(unittest.TestCase):
    def test_short_simulation_and_validation(self):
        model = Models.load()
        fleet = Fleet()
        records = []
        for args in scenarios(fleet,'DA62',START,duration=42):
            records.append(dict(name='DA62',**screen(*args,model)))
        payload = dict(seed=START,records=records,digest=signature(records))
        validate(payload,START,{'DA62':42})
        a = {r['case']:r for r in records}
        self.assertEqual(a['rough']['released'],a['calibrated']['released'])
        records[0]['fits'] = -1
        with self.assertRaises(ValueError):
            validate(payload,START,{'DA62':42})
        payload['digest'] = signature(records)
        with self.assertRaises(ValueError):
            validate(payload,START,{'DA62':42})

    def test_published_runs(self):
        with DEFAULT.with_name('endurance.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        names = sorted(Fleet().info)
        table = {(r['case'],r['aircraft'],r['method']):r for r in rows}
        self.assertEqual(len(rows),len(table))
        self.assertEqual(set(table),set(product(CASES,['all',*names],SCREENS)))
        for (case,name,method),r in table.items():
            self.assertEqual(int(r['seeds']),64)
            self.assertTrue(0<=int(r['any_response'])<=int(r['episodes'])<=int(r['calls'])<=int(r['fits']))
            rate = int(r['episodes'])*3600/int(r['seconds'])
            self.assertAlmostEqual(rate,float(r['per_hour']),delta=.0000006)
            if name=='all':
                self.assertEqual(int(r['seconds']),238080)
                for k in ('circuits','seconds','released','fits','any_response','calls','episodes'):
                    self.assertEqual(int(r[k]),sum(int(table[case,n,method][k]) for n in names))
