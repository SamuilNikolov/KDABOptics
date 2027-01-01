"""Verify matched-window recurrence, empty sets and published sky marginals."""
import unittest

import numpy as np

from .projection_sky import ARMS, PROFILES, SKIES
from .projection_sky_overlap import summarize
from .test_projection_sky import metrics


class Overlap(unittest.TestCase):
    def example(self):
        mask = np.full((5, 3, 1, 3), 3, 'u1')
        codes = np.ones((5, 5, 3, 1, 3), 'u1')
        slots = np.full((5, 3, 1, 12), 80)
        return (mask, codes, slots, np.full((5, 3), 'used'),
                np.array([0, 0, 1]), np.array([2, 2, 3]))

    def summaries(self, panel):
        return {(r['axis'], r['shift_m']): r for r in summarize(*panel)}

    def test_equal_totals_different_windows(self):
        panel = self.example()
        codes = panel[1]
        codes[:, ARMS.index(('right', 25))] = 2
        forward = codes[:, ARMS.index(('along', 25))]
        forward[:, 0, 0, 0] = 2
        first = self.summaries(panel)
        forward[:] = 1
        for k in range(5):
            forward[k, k//3, 0, k%3] = 2
        other = self.summaries(panel)
        for rows, repeated, exclusive in [(first, 1, 8), (other, 0, 4)]:
            self.assertEqual(rows['along', 25]['occurrences'], 5)
            self.assertEqual(rows['along', 25]['in_5'], repeated)
            self.assertEqual(rows['right_without_forward', 25]['in_5'], exclusive)
        # Both views from passage 0 must be removed together.
        joint = other['right_without_forward', 25]
        self.assertEqual((joint['omit_low'], joint['omit_high']), (round(1/6, 8), 1.))

    def test_nested_exclusions(self):
        panel = self.example()
        mask, codes, slots = panel[:3]
        mask[0, 0, 0, 0] = 1
        codes[0, :, 0, 0, 0] = 0
        mask[1, 0, 0, 1] = 6
        slots[2, 0, 0, 8] += 1
        slots[3, 1, 0, 2] += 1  # Receipt excluded by mask 3.
        codes[4, 0, 1, 0, 1] = 2
        codes[:, ARMS.index(('right', 25))] = np.where(codes[:, 0] > 0, 2, 0)
        rows = self.summaries(panel)
        r = rows['right_without_forward', 25]
        self.assertEqual([r[k] for k in ('scheduled', 'all_usable', 'all_reports',
                                        'all_times', 'all_quiet_times')], [9, 8, 7, 6, 5])
        self.assertEqual((r['eligible'], r['in_5'], r['eligible_passages']), (5, 5, 2))
        self.assertEqual(rows['control', 0]['in_1'], 1)

    def test_undefined_and_single_passage(self):
        panel = self.example()
        panel[1][0, 0, :2] = 2
        joint = self.summaries(panel)['right_without_forward', 25]
        self.assertEqual(joint['empty_omissions'], 1)
        self.assertIsNone(joint['omit_low'])
        panel[1][0, 0, 2] = 2
        joint = self.summaries(panel)['right_without_forward', 25]
        self.assertEqual((joint['eligible'], joint['every_per_schedule']), (0, 0.))
        self.assertIsNone(joint['every_per_eligible'])
        self.assertIsNone(joint['omit_high'])

    def test_incomplete_or_inconsistent(self):
        panel = self.example()
        with self.assertRaises(ValueError):
            self.summaries((panel[0][:4], *panel[1:]))
        panel[1][4, 1, 1, 0, 0] = 0
        with self.assertRaises(ValueError):
            self.summaries(panel)

    def test_published_recurrence(self):
        rows = metrics('sky_overlap')
        baseline = metrics('sky')
        self.assertEqual(len(rows), len(PROFILES)*(len(ARMS)+1))
        for profile in PROFILES:
            data = {(r['axis'], int(r['shift_m'])): r for r in rows if r['profile'] == profile}
            totals = {}
            for arm in (*ARMS, ('right_without_forward', 25)):
                r = data[arm]
                self.assertEqual(r['clock'], 'shared')
                bins = [int(r[f'in_{j}']) for j in range(6)]
                self.assertTrue(all(v >= 0 for v in bins))
                n = sum(bins)
                self.assertEqual(n, int(r['eligible']))
                self.assertEqual(n, int(r['all_quiet_times' if arm[1] else 'all_times']))
                self.assertEqual(int(r['occurrences']), sum(j*x for j, x in enumerate(bins)))
                self.assertEqual(round(bins[5]/3168, 8), float(r['every_per_schedule']))
                self.assertEqual(str(round(bins[5]/n, 8)) if n else '', r['every_per_eligible'])
                if arm in ARMS:
                    old = {x['sky']: x for x in baseline if x['profile'] == profile
                           and (x['axis'], int(x['shift_m'])) == arm}
                    self.assertEqual(set(old), set(SKIES))
                    for field in ('scheduled', 'passages', 'all_usable', 'all_reports',
                                  'all_times', 'all_quiet_times', 'all_report_passages'):
                        new = 'all_reports_passages' if field == 'all_report_passages' else field
                        self.assertEqual({x[field] for x in old.values()}, {r[new]})
                    totals[arm] = [int(old[s]['all_timed_response']) for s in SKIES]
                    self.assertEqual(sum(totals[arm]), int(r['occurrences']))
                    required = totals[arm]
                else:
                    required = totals['right', 25]+[n-v for v in totals['along', 25]]
                    if min(totals['right', 25]) == n:
                        self.assertEqual(bins, [int(data['along', 25][f'in_{j}'])
                                                for j in reversed(range(6))])
                self.assertLessEqual(max(0, n-sum(n-x for x in required)), bins[5])
                self.assertLessEqual(bins[5], min(required))
            self.assertEqual(data['control', 0]['in_0'], data['along', 25]['eligible'])


if __name__ == '__main__':
    unittest.main()
