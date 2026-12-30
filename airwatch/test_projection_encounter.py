"""Verify chronological blocks and the encounter denominators."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_encounter import code_blocks, contrast, count


class Encounter(unittest.TestCase):
    def test_block_codes(self):
        m = np.array([[8, 3, 15]], 'u1')
        d = np.array([[[np.nan, np.nan], [3., -4.], [0., 0.]]])
        self.assertEqual(code_blocks(m, d).tolist(), [[0, 2, 1]])
        d[0, 0, 0] = 4.
        with self.assertRaises(ValueError):
            code_blocks(m, d)

    def test_history_types(self):
        # Only the first replay has a complete, quiet baseline on identical packets.
        b = np.array([[[1, 1, 1], [1, 2, 1], [1, 2, 1], [1, 1, 0], [2, 1, 1], [0, 0, 0]]], 'u1')
        y = np.array([[[2, 2, 1], [2, 1, 1], [2, 1, 1], [2, 1, 0], [1, 1, 1], [0, 0, 0]]], 'u1')
        m = np.where(b, 3, 1).astype('u1')
        n = m.copy()
        n[0, 2, 1] = 5
        row, quiet, event = count((n, y), (m, b))
        self.assertEqual(row['blocks_new'], 5)
        self.assertEqual(row['any_new_block'], 4)
        self.assertEqual(row['new_with_control'], 1)
        self.assertEqual(row['new_with_unmatched_control'], 1)
        self.assertEqual(row['partial_new_no_control'], 1)
        self.assertEqual(row['matched_new'], 3)
        self.assertEqual(row['full_new'], 1)
        self.assertEqual(row['full_both'], 1)
        self.assertEqual(row['full_cleared'], 1)
        self.assertEqual(row['unobserved'], 1)
        self.assertEqual(row['possible_warning'], 5)
        np.testing.assert_array_equal(quiet, event)
        self.assertEqual(event.tolist(), [[True, False, False, False, False, False]])

    def test_comparison_support(self):
        q = np.eye(2, dtype=bool)
        g = np.arange(2)
        r = contrast(q, q, ~q, ~q, g, g)
        self.assertEqual(r['gained'], 2)
        self.assertEqual(r['lost'], 2)
        self.assertEqual(r['common'], 0)
        self.assertIsNone(r['common_pp'])
        with self.assertRaises(ValueError):
            contrast(q, ~q, q, q, g, g)

    def test_public_reconciliation(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'

        def read(name):
            with (root/(name+'.csv')).open(encoding='utf8') as f:
                rows = list(csv.DictReader(f))
            data = {(r['profile'], r['clock'], r['axis'], int(r['shift_m'])): r for r in rows}
            self.assertEqual(len(data), len(rows))
            return data

        old = read('report_projection')
        new = read('projection_encounter')
        self.assertEqual(set(new), set(old))
        self.assertEqual(len(new), 264)
        for key, r in new.items():
            prior = old[key]
            for col, field in [('usable', 'usable'), ('warned', 'warnings'), ('matched', 'matched'),
                               ('matched_control', 'matched_control'), ('matched_warned', 'matched_warnings'),
                               ('new', 'gained_alerts'), ('cleared', 'lost_alerts')]:
                self.assertEqual(r['blocks_'+col], prior[field])
            hist = {(i, j): int(r[f'seen{i}_warn{j}']) for i in range(4) for j in range(i+1)}
            self.assertEqual(int(r['scheduled']), 5280)
            self.assertEqual(sum(hist.values()), 5280)
            self.assertEqual(sum(i*n for (i, j), n in hist.items()), int(prior['usable']))
            self.assertEqual(sum(j*n for (i, j), n in hist.items()), int(prior['warnings']))
            self.assertEqual(int(r['any_warning']), sum(n for (i, j), n in hist.items() if j))
            self.assertEqual(int(r['possible_warning']), 5280-hist[3, 0])
            self.assertEqual(int(r['any_new_block']), int(r['matched_new'])+int(r['new_with_control']))
            self.assertEqual(int(r['matched_new']), int(r['new_with_unmatched_control'])
                             + int(r['partial_new_no_control'])+int(r['full_new']))
            if not key[-1]:
                self.assertFalse(r['vs_forward_common'])
                continue
            ref = new[*key[:2], 'along', 25]
            self.assertEqual(int(r['full_new'])-int(ref['full_new']),
                             int(r['vs_forward_gained'])-int(r['vs_forward_lost']))
            self.assertEqual(int(r['vs_forward_common_new'])-int(r['vs_forward_common_forward']),
                             int(r['vs_forward_common_gain'])-int(r['vs_forward_common_loss']))
            self.assertLessEqual(int(r['vs_forward_common']), int(r['full_quiet_control']))
