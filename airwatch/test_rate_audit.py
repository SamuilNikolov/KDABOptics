from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np

from . import rate_audit as audit
from .rate_replay import selected
from .test_weather_fleet import trial


def example():
    scene,frames = trial()
    rec,actor,gt = scene
    rec.scene = np.arange(60)/30
    for model,data in gt.items():
        for k,v in data.items():
            data[k] = np.repeat(v[:1],len(rec.scene),axis=0)
    group = {}
    for mode in (audit.BASE,*audit.MODES):
        rows = []
        for i,t in enumerate(rec.scene):
            keep = mode==audit.BASE or selected(mode,i)
            obs = deepcopy(frames[0]['observations']) if keep else []
            if i==2 and mode=='burst15':
                obs[0].update(model=None,visual_model=None)
            if i==8 and mode=='regular15':
                obs.pop(0)
            rows.append(dict(frame=i,t=t,observations=obs,compute_ms=40. if keep else None))
        group[mode] = rows
    return ('DA42','landing','stock'),scene,group


class RateAuditTests(TestCase):
    def test_gap_is_neither_miss_nor_withheld(self):
        result = audit.compare([example()])
        totals = {r['mode']:r for r in result['coverage'] if r['actor']==r['coat']=='all' and r['role']=='target'}
        self.assertEqual(totals['regular10']['skipped'],40)
        self.assertEqual(totals['regular10']['correct'],20)
        self.assertEqual(totals['regular15']['missed'],1)
        self.assertEqual(totals['burst15']['abstained'],1)
        self.assertEqual(totals['burst15']['skipped'],30)
        pairs = {(r['baseline'],r['variant']):r for r in result['effects'] if r['role']=='target'}
        direct = pairs['regular15','burst15']
        self.assertEqual((direct['shared'],direct['localized_both'],direct['lost']),(15,15,1))
        self.assertEqual(pairs['full30','regular15']['localized_both'],29)
        self.assertEqual(len(result['errors']),60+20+30+30+48)

    def test_cost_uses_actual_spacing_and_includes_trailing_boundary(self):
        times = {r['mode']:r for r in audit.compare([example()])['timing']}
        flat = times['regular15']
        burst = times['burst15']
        self.assertEqual((flat['over_budget'],flat['over_next_tick']),(30,0))
        self.assertEqual((burst['over_budget'],burst['over_next_tick']),(30,25))
        self.assertEqual(flat['analysis_ms_per_scene_s'],600.)
        self.assertEqual(burst['analysis_ms_per_scene_s'],600.)
        self.assertEqual(burst['max_interval_ms'],233.3333)
        self.assertEqual(burst['longest_no_correct_frames'],6)

    def test_duplicate_missing_or_invalid_records_fail(self):
        record = example()
        with self.assertRaisesRegex(ValueError,'duplicate'):
            audit.compare([record,record])
        row = record[-1]['burst15'][6]
        row['observations'] = record[-1]['full30'][6]['observations']
        with self.assertRaisesRegex(ValueError,'skipped'):
            audit.compare([record])
        with TemporaryDirectory() as folder,self.assertRaises(ValueError):
            audit.audit(Path(folder),Path(folder))

    def test_empty_angle_subset_is_not_a_zero_error(self):
        value = audit.paired([[('miss',np.nan)],[('correct',.2)]])
        self.assertEqual((value['shared'],value['localized_both'],value['gained']),(1,0,1))
        self.assertIsNone(value['variant_deg95'])
