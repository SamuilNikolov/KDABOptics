from itertools import product
import unittest

from . import sight_report as report,check_sight as check


class EnvelopePanels(unittest.TestCase):
    def test_inventory_and_assumption_loss(self):
        clips = [f'WX_{w}_{f}_{a}' for w,f,a in product(
            ['Heavy','ReserveLight','ReserveSquall'],['departure','landing'],
            ['C172P','DA42','DA62','A320neo','B739']) if w!='Heavy' or a.startswith('DA')]
        fixed = dict(low=0.,high=150.,count=2,time=4.06,target=0.,present=True,
                     optical=True,position=True,motion=True,valid=True,covered=True)
        first = dict(fixed,low=2.,time=.46,target=25.,position=False,valid=False)
        rows = {k:{c:dict(ready=45,valid=40,possible=True,first=None,fixed=fixed)
                   for c in check.CASES} for k in check.RULES}
        rows['synchronized']['side25']['first'] = first
        jobs = ((dict(clip=c,profile=p,seed=i),rows)
                for c,p,i in product(clips,check.PROFILES,range(12)))
        table = list(report.panels(jobs))
        self.assertEqual(check.reconcile(table,clips),110592)
        selected = next(r for r in table if r['scope']=='all' and r['case']=='side25'
                        and r['rule']=='synchronized')
        self.assertEqual((selected['first'],selected['first_valid']),(288,0))
        selected['first_supported'] += 1
        with self.assertRaises(ValueError):
            check.reconcile(table,clips)
