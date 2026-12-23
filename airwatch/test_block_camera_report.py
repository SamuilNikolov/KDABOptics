from itertools import product
import unittest

from .block_camera_report import panels
from .check_block_camera import reconcile,identifier,PROFILES,METHODS,CASES
from .test_block_camera import event,silent


class ImageAuditTests(unittest.TestCase):
    def test_reconcile_all_and_lost_control(self):
        clips = [f'WX_{weather}_{phase}_{actor}' for weather,phase,actor in product(
            ['Heavy','ReserveLight','ReserveSquall'],['departure','landing'],
            ['C172P','DA42','DA62','A320neo','B739']) if weather!='Heavy' or actor.startswith('DA')]
        jobs = [dict(clip=c,seed=i,profile=p) for i,c,p in product(range(12),sorted(clips),PROFILES)]
        plan = dict(clips=clips,experiment='block891',split='development',profiles=PROFILES,
                    methods=METHODS,cases=CASES,tasks=identifier(jobs))
        sample = silent()
        sample['side25']['methods']['robust45']['first'] = event()
        sample['mixed']['methods']['robust45']['first'] = dict(event(),quality='unknown')
        summary = list(panels((s,sample) for s in jobs))
        self.assertEqual(reconcile(plan,summary),63360)
        row = next(r for r in summary if r['case']=='side25' and r['method']=='robust45')
        self.assertEqual(row['accurate_gained'],row['stations'])
        row['accurate_gained'] -= 1
        with self.assertRaises(ValueError):
            reconcile(plan,summary)

    def test_pending_measurement_excludes_verified_result(self):
        r = silent()
        r['noisy']['ready'] = r['noisy']['eligible'] = 0
        r['side25']['methods']['robust45']['first'] = event()
        data = list(panels([(dict(profile='nominal',clip='WX_Heavy_landing_DA42'),r)]))
        result = next(x for x in data if x['method']=='robust45' and x['case']=='side25')
        self.assertEqual((result['raw'],result['quiet'],result['checked']),(1,0,0))
