from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from flight import Fleet
from . import region_report as report
from .check_archive import rows,verify_files
from .check_region import reconcile
from .phase_inputs import CONDITIONS,scenario,displacement
from .region_campaign import measure,protocol,schedule,validate
from .region_trial import targets


class RegionCampaignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = dict(actor='DA42',phase='crosswind',hz=5,condition='matched',seed=0)
        cls.fleet = Fleet()
        cls.rows = measure(cls.fleet,cls.spec)

    def test_schedule_and_monotonicity(self):
        self.assertEqual(len(list(schedule(protocol(8)))),1600)
        validate(self.spec,self.rows)
        for k,v in [('initial_scale',1.9),('required',1.e4),('violations',46),('late_scale_m',-1.)]:
            broken = deepcopy(self.rows)
            broken[-1][k] = v
            with self.subTest(k=k),self.assertRaises(ValueError):
                validate(self.spec,broken)

    def test_truth_frame_and_timing(self):
        scene = scenario(self.fleet,**self.spec)
        for c in ['noisy','delay','radial150','side25']:
            y = targets(scene,displacement(scene,c,-1),c)
            expected = np.zeros_like(y)
            if c=='side25':
                expected[scene.t>=0,0] = -25.
            np.testing.assert_allclose(y,expected,atol=1.e-7)

    def test_only_calibration_controls(self):
        data = [dict(actor=i,seed=seed,phase='phase',required=i+1,condition=s,
                     case=c,bound=.25,method='nominal')
                for i in range(40) for seed in (0,4) for s in CONDITIONS for c in ('noisy','delay','side25')]
        # 39th smallest maximum out of 40 distinct stations.
        expected = {(.25,'nominal'):39}
        self.assertEqual(report.calibrate(data),expected)
        for r in data:
            if r['seed']==4 or r['case']=='side25':
                r['required'] = 1000.
        self.assertEqual(report.calibrate(data),expected)
        with self.assertRaises(ValueError):
            report.calibrate(data[1:])

    def test_archive_roundtrip(self):
        # Replicate one fixture only for archive accounting and readback.
        controls = {(r['method'],r['bound']):r['peak'] for r in self.rows if r['case']=='noisy'}
        data = [dict(r,control=controls[r['method'],r['bound']],seed=seed,condition=s,phase='base',actor=i)
                for seed in (0,4) for s in CONDITIONS for i in range(20) for r in self.rows]
        with TemporaryDirectory() as tmp,patch.object(report,'collect',return_value=data):
            root = Path(tmp)
            (root/'plan.json').write_text('{}',encoding='utf8')
            out = root/'tables'
            report.publish(root,out)
            self.assertEqual(verify_files(out),1)
            panels = rows(out/'summary.csv')
            self.assertEqual(reconcile(panels,20),16000)
            for k in ('threshold','fixed_covered','tuned_paired','initial_scale_p50','fixed_delay_s_n'):
                with self.subTest(k=k),self.assertRaises(ValueError):
                    reconcile([dict(panels[0],**{k:'900'})]+panels[1:],20)
