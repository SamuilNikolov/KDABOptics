from itertools import product
import unittest

from . import window_report as report,check_window as check


class ClockTableTests(unittest.TestCase):
    def test_overlapping_reference(self):
        current = dict(single={s:{'side25':dict(first=None,fixed=None)} for s in ('12','24')})
        previous = {s:{'side25':dict(first=dict(packet=44),fixed=None)} for s in ('wide','clock')}
        report.matched(current,previous)
        previous['wide']['side25']['first']['packet'] = 43
        with self.assertRaises(ValueError):
            report.matched(current,previous)

    def test_whole_grid_and_accounting(self):
        clips = [f'WX_{w}_{f}_{a}' for w,f,a in product(
            ['Heavy','ReserveLight','ReserveSquall'],['departure','landing'],
            ['C172P','DA42','DA62','A320neo','B739']) if w!='Heavy' or a.startswith('DA')]
        event = dict(valid=True,time=.74,lower=8.,target=25.,sensor=True,geometry=True)
        silent = dict(ready=44,valid=42,possible=True,first=None,fixed=None)
        rows = {k:{str(n):{c:silent for c in check.CASES} for n in check.NOISE} for k in check.METHODS}
        rows['nearest']['12']['side25'] = dict(silent,first=event)
        entries = ((dict(clip=c,profile=p,seed=i),rows)
                   for c,p,i in product(clips,check.PROFILES,range(12)))
        data = list(report.panels(entries))
        results = check.reconcile(data,clips)
        r = results['all','nominal','side25',12,'nearest']
        self.assertEqual(r['prompt_gained'],288)
        self.assertEqual(r['supported_lost'],0)
        data[0]['raw_gained'] += 1
        with self.assertRaises(ValueError):
            check.reconcile(data,clips)
