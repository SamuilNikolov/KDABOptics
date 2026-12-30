"""Identity and subset checks for the component analysis on unshifted reports."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_terms import SUBSETS, paired, separate, subsets, summarize


class Terms(unittest.TestCase):
    def test_missing_and_cancelled(self):
        mask = np.array([[5, 2]], dtype='u1')
        a = np.zeros((1, 2, 4, 2))
        a[:, 0, 1::2] = np.nan
        b = a+[3., 4.]
        c = b+[-3., -4.]
        d = c+[1., 0.]
        terms = separate(a, b, c, d, mask, 1000.)
        all_sets = subsets(terms)
        self.assertTrue(np.isnan(all_sets[:, 0, 1]).all())
        np.testing.assert_array_equal(all_sets[7, 0, 0], [1., 0.])
        np.testing.assert_array_equal(all_sets[3, 0, 0], [0., 0.])
        np.testing.assert_array_equal(all_sets[6, 0, 0], [-2., -4.])
        np.testing.assert_array_equal(all_sets[0, 0, 0], [0., 0.])
        a[0, 0, 0] = np.nan
        with self.assertRaises(ValueError):
            separate(a, b, c, d, mask, 1000.)
        terms[2, 0, 0, 0] = np.nan
        with self.assertRaises(ValueError):
            subsets(terms)

    def test_combination_and_overlaps(self):
        records = []
        for x in [[0., 2., 3.], [6., -6., 0.], [1., 0., 5.], [6., 0., 0.]]:
            y = np.array(x)
            records.append(dict(terms=np.stack([y, 0*y], axis=-1).reshape(3, 1, 1, 2),
                                outside=np.zeros((1, 1), 'u1')))
        rows = list(summarize('t', 't', records, np.arange(4), np.array([0, 0, 1, 1])))
        self.assertEqual(rows[7]['warnings'], 3)
        self.assertEqual(rows[0]['original_pattern'], 1)
        self.assertEqual(rows[0]['common_pattern'], 1)
        self.assertEqual(rows[4]['common_pattern'], 1)
        self.assertEqual(rows[6]['retained'], 2)
        self.assertEqual(rows[6]['gained'], 1)
        self.assertEqual(rows[3]['twice_dot'], -18.)
        self.assertEqual(rows[6]['twice_dot'], 3.)

    def test_omissions(self):
        x = np.array([0, 1, 0, 0], bool)
        y = np.array([1, 0, 1, 0], bool)
        groups = np.array([0, 0, 1, 2])
        r = paired(x, y, groups, np.array([1, 1, 1, 2]))
        self.assertEqual(r['equal_pp'], 33.333333)
        self.assertEqual(r['omit_seed_low_pp'], 0.)
        self.assertEqual(r['omit_seed_high_pp'], 50.)
        with self.assertRaises(ValueError):
            paired(x, y, groups, np.arange(4))

    def test_public_reconciliation(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'projection_anchors.csv').open(encoding='utf8') as f:
            earlier = {(r['profile'], r['clock']): r for r in csv.DictReader(f)
                       if r['axis'] == 'control' and r['subset'] == 'all'}
        with (root/'projection_terms.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        data = {(r['profile'], r['clock'], r['subset']): r for r in rows}
        self.assertEqual(len(data), 64)
        self.assertEqual(len(rows), len(data))
        self.assertEqual(len(earlier), 8)
        for k, ref in earlier.items():
            items = [data[(*k, sub)] for sub in SUBSETS]
            self.assertEqual(items[0]['warnings'], '0')
            self.assertEqual(items[7]['warnings'], ref['measured'])
            self.assertEqual(items[6]['warnings'], ref['reference'])
            self.assertEqual(items[6]['retained'], ref['both'])
            self.assertEqual(items[6]['lost'], ref['measured_only'])
            self.assertEqual(items[6]['gained'], ref['reference_only'])
            self.assertEqual(sum(int(r['common_pattern']) for r in items), int(ref['both']))
            self.assertEqual(sum(int(r['original_pattern']) for r in items), int(ref['measured']))
            for r in items:
                self.assertEqual(r['usable'], ref['usable'])
                self.assertEqual(r['scheduled'], ref['windows'])
                self.assertEqual(int(r['retained'])+int(r['lost']), int(ref['measured']))
                self.assertEqual(int(r['retained'])+int(r['gained']), int(r['warnings']))
            energy = sum(float(items[j]['mean_squared']) for j in (1, 2, 4))
            cross = sum(float(items[j]['twice_dot']) for j in (3, 5, 6))
            self.assertAlmostEqual(energy+cross, float(items[7]['mean_squared']), places=7)
