import csv
from itertools import product
from pathlib import Path
import unittest

import numpy as np

from .projection_selection import ARMS, METRICS, POLICIES, extrema, outcomes, summarize


def records(stem):
    with (Path(__file__).resolve().parents[1]/f'docs/metrics/projection_{stem}.csv').open() as source:
        return list(csv.DictReader(source))


class SelectionTest(unittest.TestCase):
    def test_candidate_fixed_across_reports_and_shifts(self):
        calls = np.ones((2, 5, 1, 2), 'u1')
        calls[0, 4, 0, 0] = calls[1, 4, 0, 1] = 2
        calls[0, 2, 0, 1] = calls[1, 2, 0, 0] = 2
        _, data = outcomes(calls)
        limits, _, _ = extrema(data)
        np.testing.assert_array_equal(limits[:, :, 5], [[0, 0], [-2, 2]])
        # If both shifts always warn together, the contrast is zero even if each count varies.
        calls[0, [2, 4]] = 1
        calls[1, [2, 4]] = 2
        limits, _, _ = extrema(outcomes(calls)[1])
        np.testing.assert_array_equal(limits[0, :, 4], [0, 2])
        np.testing.assert_array_equal(limits[:, :, 5], 0)

    def test_missing_and_false_control(self):
        calls = np.full((2, 5, 1, 3), 2, 'u1')
        calls[:, :, :, 0] = 0
        calls[1, 0, 0, 2] = 1
        valid, events = outcomes(calls)
        np.testing.assert_array_equal(valid, [[False, True, True]])
        np.testing.assert_array_equal(events[1, 0], [[0, 1, 0]])
        np.testing.assert_array_equal(events[1, 2], [[0, 0, 1]])
        calls[1, 0, 0, 0] = 1
        with self.assertRaises(ValueError):
            outcomes(calls)

    def test_enumerate_choice_vectors(self):
        rng = np.random.default_rng(612)
        sizes = np.array([1, 2, 3, 2])
        groups = np.array([1, 1, 1, 2])
        support = np.ones((4, 96, 3), bool)
        obs = [outcomes(rng.integers(1, 3, (n, 5, 96, 3)))[1] for n in sizes]
        counts = [v.sum((2, 3)) for v in obs]
        rows = list(summarize(groups, sizes, support, np.stack([v[0] for v in counts]),
                              np.stack([extrema(v)[0] for v in obs])))
        all_choices = np.array(list(product(*counts)))
        totals = all_choices.sum(1)
        equal = (all_choices[:, :3].mean(1)+all_choices[:, 3])*50./288
        for j, r in enumerate(rows[::2]):
            self.assertEqual(len(all_choices), r['choices'])
            self.assertEqual(totals[:, j].min(), r['low_total'])
            self.assertEqual(totals[:, j].max(), r['high_total'])
            self.assertAlmostEqual(equal[:, j].min(), r['low_equal'])
            self.assertAlmostEqual(equal[:, j].max(), r['high_equal'])

    def test_public_support_and_contrasts(self):
        raw = records('selection')
        rows = {(r['metric'], r['policy']): r for r in raw}
        self.assertEqual(len(rows), len(raw))
        self.assertEqual(set(rows), set(product(METRICS, POLICIES)))
        source = {(r['axis'], int(r['shift_m'])): r for r in records('set')
                  if r['profile'] == 'guarded' and r['sky'] == 'all' and r['clock'] == 'shared'}
        for (metric, policy), row in rows.items():
            n = int(row['scheduled'])
            self.assertEqual(2**12 * 3**3, int(row['choices']))
            self.assertEqual(n, int(row['views'])*96*3)
            for s in ('low', 'high'):
                self.assertEqual(int(row[s+'_total']), int(row['original'])+int(row[s+'_added']))
                self.assertAlmostEqual(float(row[s+'_pooled']), 100*int(row[s+'_total'])/n)
                if metric == 'control':
                    self.assertAlmostEqual(float(row[s+'_usable_pct']),
                                           100*int(row[s+'_total'])/int(row['usable']))
                else:
                    self.assertEqual(row[s+'_usable_pct'], '')
            self.assertLessEqual(int(row['low_total']), int(row['motion']))
            self.assertLessEqual(int(row['motion']), int(row['high_total']))
            alt = rows[metric, 'window']
            self.assertLessEqual(int(alt['low_total']), int(row['low_total']))
            self.assertGreaterEqual(int(alt['high_total']), int(row['high_total']))
            if metric in METRICS[:5]:
                ref = source[ARMS[METRICS.index(metric)]]
                self.assertEqual(row['usable'], ref['total_usable'])
                self.assertEqual(row['original_usable'], ref['original_usable'])
                self.assertEqual(row['original'], ref['original_event'])
                self.assertEqual(int(row['motion']), int(ref['original_event'])+int(ref['matched_event']))
            else:
                x, y = metric.split('_minus_')
                for k in ('original', 'motion'):
                    self.assertEqual(int(row[k]), int(rows[x, policy][k])-int(rows[y, policy][k]))
        control = source['control', 0]
        self.assertEqual(rows['control', 'window']['low_added'], control['control_warn'])
        self.assertEqual(int(rows['control', 'window']['high_added']),
                         int(control['control_warn'])+int(control['control_mixed']))
