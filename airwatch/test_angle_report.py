import unittest

from .angle_controls import ANGLES,design
from .angle_report import panels
from .check_angle import reconcile


def dummy(spec):
    n = 4800 if spec['actor'] in ('A320neo','B739') else 3000
    ready = n*9//10 if spec['mode'] in ('interrupted','both') else n-5
    return dict(packets=[n,0,0],eligible=[ready,0,0],methods={
        m:dict(active=[3,0,0],level=[1,0,0],jump=[1,0,0],both=[1,0,0]) for m in ANGLES})


class AngleReportTests(unittest.TestCase):
    def test_counts_and_empty_cells(self):
        plan,specs = design()
        data = list(panels((s,dummy(s)) for s in specs))
        self.assertEqual(reconcile(plan,data),5356800)
        empty = next(r for r in data if not r['packets'])
        self.assertIsNone(empty['episodes_per_hour'])
        self.assertIsNone(empty['active_fraction'])
        all_ = next(r for r in data if r['scope']==r['distance']=='all')
        all_['jump'] -= 1
        all_['both'] += 1
        with self.assertRaises(ValueError):
            reconcile(plan,data)
