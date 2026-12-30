"""Hand checks and exhaustive matching on the integer exposure grid."""
import csv
from itertools import combinations
from pathlib import Path
import unittest

import numpy as np

from .projection_frame_tie import choices, membership, paired_effect


def table(stem):
    with (Path(__file__).resolve().parents[1]/f'docs/metrics/{stem}.csv').open() as f:
        return list(csv.DictReader(f))


class FrameTieTest(unittest.TestCase):
    def test_enumerate_small_tracks(self):
        queries = np.arange(476, 521)
        for k in range(6):
            for times in combinations(range(60, 65), k):
                for receipt in (480, 494, 512, 520):
                    chosen = choices(np.array(times, int), queries, np.full_like(queries, receipt),
                                     np.ones(queries.shape, bool))
                    for mode in range(3):
                        exact = []
                        for x in queries:
                            t = x+int(mode == 2)
                            valid = [s for s in times if 480 <= t <= receipt and 8*s <= receipt
                                     and abs(8*s-t) <= 12]
                            if mode == 1:
                                valid.reverse()
                            exact.append(min(valid, default=-1, key=lambda a: abs(8*a-t)))
                        np.testing.assert_array_equal(chosen[mode], exact)

    def test_gaps_and_loss(self):
        t = np.array([484, 488, 492, 492])
        r = np.full_like(t, 520)
        keep = np.array([True, True, True, False])
        for gap in (1, 2, 3):
            values = choices(np.array([60, 60+gap]), t, r, keep)
            self.assertEqual(list(values[:, gap-1]), [60, 60+gap, 60+gap])
            self.assertTrue((values[:, -1] == -1).all())
        self.assertEqual(list(choices(np.array([60]), t, r, keep)[:, 2]), [60, 60, -1])

    def test_mask_order_and_invalid(self):
        choices_by_rule = np.full((1, 3, 1, 12), 60, int)
        choices_by_rule[:, 1:, :, [0, 3, 5, 6, 11]] += 1
        self.assertEqual(membership(choices_by_rule).ravel().tolist(), [9, 6, 8])
        choices_by_rule[0, 2, 0, 1] = 62
        with self.assertRaises(ValueError):
            membership(choices_by_rule)
        x = np.array([490])
        for slots in (np.array([60, 60]), np.array([59]), np.array([60.1])):
            with self.assertRaises(ValueError):
                choices(slots, x, x, x > 0)

    def test_weighting(self):
        d = paired_effect(np.array([[1, 1], [1, 1], [-1, -1]]), np.array([1, 1, 2]))
        self.assertAlmostEqual(d['pooled_pp'], 100/3)
        self.assertEqual(d['equal_pp'], 0)
        self.assertEqual((d['omit_low_pp'], d['omit_high_pp']), (-100, 100))

    def test_reconcile(self):
        ref = {(x['clock'], x['axis'], x['shift_m']): x for x in table('report_projection')
               if x['profile'] == 'guarded'}
        records = table('projection_frame_tie')
        self.assertEqual(len(records), 10)
        data = {(x['clock'], x['axis'], x['shift_m']): x for x in records}
        self.assertEqual(len(data), 10)
        for key, x in data.items():
            prior = ref[key]
            self.assertEqual(x['usable'], prior['usable'])
            self.assertEqual(x['early_warn'], prior['warnings'])
            self.assertEqual(x['early_event'], prior['gained_alerts' if key[1] != 'control' else 'warnings'])
            self.assertEqual(sum(int(x[f'gap_{g}']) for g in ('one', 'two', 'three')), int(x['ties']))
            self.assertEqual(int(x['late_event'])-int(x['early_event']),
                             int(x['added_event'])-int(x['removed_event']))
            self.assertEqual(int(x['late_warn'])-int(x['early_warn']), int(x['added'])-int(x['removed']))
            self.assertLessEqual(int(x['added'])+int(x['removed']), int(x['affected']))
            self.assertLessEqual(int(x['tick_diff']), int(x['tick_lost']))
        for clock in ('shared', 'late100'):
            control = data[clock, 'control', '0']
            f, b = [data[clock, 'along', m] for m in ('25', '-25')]
            contrasts = []
            for side in ('early', 'late'):
                k = 'common_'+side
                self.assertEqual(f['common'], b['common'])
                self.assertEqual(control['signed_eligible'], f['common'])
                value = int(f[k])-int(b[k])
                self.assertEqual(int(control[side+'_forward_minus_behind']), value)
                contrasts.append(value)
            self.assertAlmostEqual(float(control['pooled_pp']), 100*(contrasts[1]-contrasts[0])/15840)
            self.assertEqual(sum(int(control[k]) for k in ('higher', 'lower', 'tied')), 9)
