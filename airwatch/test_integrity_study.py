import csv
import json
from pathlib import Path
import unittest

import numpy as np

from .check_archive import verify_files
from .integrity_study import alter,axes


class ReplayTests(unittest.TestCase):
    def test_swapping_reports_preserves_input(self):
        p = dict(a=dict(enu=np.array([10,200,0.])),b=dict(enu=np.array([20,100,10.])))
        for kind in ('right','up','radial','gap','all_gap','common','converge','swap','noisy'):
            q = alter(kind,10,p,'a','b',np.zeros(3),1,p,np.ones(3))
            self.assertEqual(p['a']['enu'][0],10)
            self.assertEqual(p['b']['enu'][0],20)
            if kind=='swap':
                self.assertIs(q['a'],p['b'])
            if kind in ('right','up','radial'):
                delta = q['a']['enu']-p['a']['enu']
                self.assertAlmostEqual(np.linalg.norm(delta),10)
                self.assertAlmostEqual(delta@axes(p['a']['enu'],np.zeros(3))[kind],10)

    def test_study_archive(self):
        folder = Path(__file__).resolve().parents[1]/'docs/metrics/integrity_830'
        self.assertEqual(verify_files(folder),2)
        with (folder/'events.csv').open() as f:
            rows = {(r['mode'],r['change'],r['magnitude_m']):r for r in csv.DictReader(f) if r['scope']=='all'}
        self.assertEqual(sum(int(r['windows']) for r in rows.values()),7056)
        self.assertEqual(rows['prior','nominal','0']['set_mismatch'],'0')
        self.assertEqual(rows['prior','right','10']['set_mismatch'],'144')
        self.assertEqual(rows['cold','swap','0']['wrong_link'],'72')
        self.assertEqual(rows['prior','radial','500']['set_mismatch'],'0')
        self.assertEqual(rows['prior','gap','0']['report_gap'],'72')
        manifest = json.loads((folder/'manifest.json').read_text())
        self.assertEqual(len(manifest['receipt']['inputs']['clips']),24)
