"""Audit calibration-index and passage sensitivity summaries."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_omissions import omitted

SOURCE = Path(__file__).resolve().parents[1]/'docs'/'metrics'


class OmissionTests(unittest.TestCase):
    def test_keep_all_dimensions_paired(self):
        x = np.zeros((2, 3, 4, 3))
        x[0, 0] = 1.
        np.testing.assert_allclose(omitted(x, 0), [0., 100./3])
        np.testing.assert_allclose(omitted(x, 1), [0., 25., 25.])
        np.testing.assert_allclose(omitted(x, 2), [100./6]*4)
        with self.assertRaises(ValueError):
            omitted(x, 3)

    def test_public_summary(self):
        with (SOURCE/'projection_anchors.csv').open() as f:
            base = {(r['axis'], r['shift_m']): r for r in csv.DictReader(f)
                    if (r['profile'], r['clock'], r['subset']) == ('guarded', 'shared', 'all')}
        with (SOURCE/'projection_omissions.csv').open() as f:
            rows = list(csv.DictReader(f))
        keys = {(r['axis'], r['shift_m'], r['measure'], r['omitted_factor']) for r in rows}
        self.assertEqual((len(rows), len(keys)), (45, 45))
        for r in rows:
            factor = r['omitted_factor']
            self.assertEqual(int(r['levels']), {'passage': 9, 'donor_image_index': 6,
                                                'donor_report_index': 16}[factor])
            full = float(r['full'])
            self.assertLessEqual(float(r['low']), full)
            self.assertLessEqual(full, float(r['high']))
            parent = base[r['axis'], r['shift_m']]
            suffix = '' if r['shift_m'] == '0' else '_new'
            if r['measure'] == 'difference':
                key = 'equal_pp' if factor == 'passage' else 'pooled_pp'
                self.assertEqual(full, float(parent[key+suffix]))
                if factor == 'passage':
                    for bound in ['low', 'high']:
                        self.assertEqual(float(r[bound]), float(parent['omit_'+bound+'_pp'+suffix]))
            elif factor != 'passage':
                self.assertAlmostEqual(full, 100*int(parent[r['measure']+suffix])/int(parent['windows']), places=5)


if __name__ == '__main__':
    unittest.main()
