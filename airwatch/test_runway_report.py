from itertools import product
import unittest

from . import check_runway as check,runway_report as report,runway_camera as sim
from .test_runway_camera import clip,Flight


class RunwayTables(unittest.TestCase):
    def test_coverage_and_subgroups(self):
        clips = [f'WX_{w}_{phase}_{actor}' for w,phase,actor in product(
            ('Heavy','ReserveLight','ReserveSquall'),('landing','departure'),
            ('DA42','DA62','B739','A320neo','C172P')) if w!='Heavy' or actor.startswith('DA')]
        results = sim.evaluate(Flight(),clip(),dict(clip='test',seed=0,profile='nominal'))
        entries = ((dict(clip=c,profile=p),results) for c,p in product(clips,check.PROFILES))
        data = list(report.summarize(entries))
        for r in data:
            for k in (*check.COUNTS,'time_n','bound_n','width_n','fixed_width_n'):
                r[k] *= 12
        self.assertEqual(check.reconcile(data,clips),456192)
        data[-1]['raw'] += 1
        with self.assertRaises(ValueError):
            check.reconcile(data,clips)

    def test_inconsistent_support(self):
        x = dict(valid=False,time=1.,low=-20.,high=-10.,truth=5.,optical=True,motion=False,sensor=False)
        row = dict(first=x,fixed=None,ready=40,valid=0,possible=False)
        counts,values = report.score(row)
        self.assertTrue(counts['wrong_sign'] and counts['sensor_failed'] and counts['motion_failed'])
        self.assertFalse(counts['supported'])
        self.assertFalse(values)
