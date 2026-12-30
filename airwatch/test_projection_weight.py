"""Paired weighted residual comparisons, withheld folds and common controls."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_weight import CASES, LABELS, events, fit, score, summarize


class Weighted(unittest.TestCase):
    def test_components_and_boundaries(self):
        m = np.full((len(CASES), 5, 2), 3, 'u1')
        d = np.zeros((*m.shape, 2))
        d[0, 0] = [(4., -5.), (-4., 0.)]
        m[0, 1, 0] = 8
        with self.assertRaises(ValueError):
            score(d, m)
        d[0, 1, 0] = np.nan
        v = score(d, m)
        np.testing.assert_array_equal(v[2, 0, 0], [5., 4.])
        c = events(v, np.full((3, 5), 5.), m)
        self.assertEqual(list(c[:, 0, 0, 0]), [1, 0, 1])
        self.assertEqual(list(c[:, 0, 1, 0]), [255]*3)
        m[0, 1, 0] = 16
        with self.assertRaises(ValueError):
            events(v, np.full((3, 5), 5.), m)

    def test_all_three_controls_quiet(self):
        m = np.full((len(CASES), 5, 2), 3, 'u1')
        c = np.zeros((3, *m.shape), 'u1')
        for j in range(3):
            c[j, 0, j, 0] = 1
        c[2, 1] = 1
        c[1, 1, 0, 1] = 1
        m[1, 4, 1] = 5
        s = np.arange(5)
        cuts, records = fit(np.ones((3, 5, 2)), s, 95)
        rows = list(summarize('test', 'shared', cuts, records, c, m, s, s))
        self.assertEqual(rows[5]['raw'], 10)
        self.assertEqual(rows[5]['response'], 8)
        self.assertEqual(rows[5]['common_quiet'], 6)
        self.assertEqual(rows[5]['common_response'], 6)
        self.assertEqual(rows[5]['horizontal_common_gain'], 5)
        self.assertEqual(rows[5]['norm_common_gain'], 6)
        c[:, 0] = 1
        r = list(summarize('test', 'shared', cuts, records, c, m, s, s))[5]
        self.assertIsNone(r['common_pct'])

    def test_public_reconciliation(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'projection_height.csv').open(encoding='utf8') as f:
            old = {}
            for r in csv.DictReader(f):
                h, m = int(r['up_m']), int(r['shift_m'])
                if not h or (abs(h) == 25 and not m):
                    old[r['profile'], r['clock'], 'up' if h else r['axis'], h or m, r['rule']] = r
        with (root/'projection_weight.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        data = {(r['profile'], r['clock'], r['axis'], int(r['shift_m']), r['rule']): r for r in rows}
        self.assertEqual(len(data), len(rows))
        self.assertEqual(len(rows), 84)
        for key, r in data.items():
            p, t, a, m, rule = key
            self.assertIn(rule, LABELS)
            self.assertEqual(r['scheduled'], '15840')
            if rule != 'weighted':
                prior = old[key]
                for col in ('usable', 'raw', 'matched', 'matched_control', 'cleared'):
                    self.assertEqual(r[col], prior['matched_base' if col == 'matched_control' else col])
                self.assertEqual(r['response'], prior['new' if m else 'raw'])
            for peer in LABELS[:2]:
                ref = data[p, t, a, m, peer]
                self.assertEqual(int(r['response'])-int(ref['response']),
                                 int(r[peer+'_gained'])-int(r[peer+'_lost']))
                self.assertEqual(r['common_quiet'], ref['common_quiet'])
                if m:
                    self.assertEqual(int(r['common_response'])-int(ref['common_response']),
                                     int(r[peer+'_common_gain'])-int(r[peer+'_common_loss']))
                    self.assertLessEqual(int(r['common_response']), int(r['common_quiet']))
