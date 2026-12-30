"""Independent small-schedule and paired accounting checks for image interpolation."""
import csv
from itertools import combinations
from pathlib import Path
import unittest

import numpy as np

from .projection_interpolate import KINDS, MODES, endpoints, positions


def records(stem):
    with (Path(__file__).resolve().parents[1]/f'docs/metrics/projection_{stem}.csv').open() as source:
        return list(csv.DictReader(source))


class InterpolateTest(unittest.TestCase):
    def test_exhaustive(self):
        queries = np.arange(476, 521)
        keep = np.ones(queries.shape, bool)
        for k in range(6):
            for times in combinations(range(60, 65), k):
                for receipt in (480, 494, 512, 520):
                    chosen, w, kind = endpoints(np.array(times, int), queries,
                                                 np.full_like(queries, receipt), keep, True)
                    for j, t in enumerate(queries):
                        ok = [s for s in times if 480 <= t <= receipt and 8*s <= receipt and abs(8*s-t) <= 12]
                        a = min(ok, default=-1, key=lambda x: abs(8*x-t))
                        b = min(reversed(ok), default=-1, key=lambda x: abs(8*x-t))
                        left = [s for s in ok if 8*s <= t]
                        right = [s for s in ok if 8*s >= t]
                        bracket = (max(left), min(right)) if left and right else (-1, -1)
                        backup = bracket if left and right else (a, a)
                        self.assertEqual(chosen[:, j].tolist(),
                                         [[a, a], [b, b], list(bracket), list(backup)])
                        if left and right:
                            x, y = bracket
                            self.assertAlmostEqual(w[2, j], (t/8-x)/(y-x) if x != y else 0.)
                            reason = 'exact' if x == y else 'midpoint' if a != b else 'other'
                        else:
                            self.assertTrue(np.isnan(w[2, j]))
                            reason = 'fallback' if ok else 'gap'
                        self.assertEqual(KINDS[kind[j]], reason)

    def test_linear_motion(self):
        q = np.array([480, 486, 492, 498, 504, 510])
        s = np.array([60, 61, 63])
        ends, w, kind = endpoints(s, q, q+12, np.ones(len(q), bool), True)
        points = np.full((64, 2), np.nan)
        points[s] = np.column_stack((8*s+10, -16*s))
        xy = positions(points, ends, w)
        self.assertEqual([KINDS[k] for k in kind], ['exact', 'other', 'other', 'other', 'exact', 'fallback'])
        np.testing.assert_allclose(xy[2, :-1], np.column_stack((q+10, -2*q))[:-1])
        self.assertTrue(np.isnan(xy[2, -1]).all())
        np.testing.assert_array_equal(xy[3, -1], points[63])

    def test_missing_and_no_track(self):
        q = np.array([480, 481])
        keep = np.array([True, False])
        for lock, expected in ((True, 'gap'), (False, 'no_track')):
            x, w, kind = endpoints(np.array([], int), q, q, keep, lock)
            self.assertTrue((x == -1).all())
            self.assertTrue(np.isnan(w).all())
            self.assertEqual([KINDS[k] for k in kind], [expected, 'dropped'])
        with self.assertRaises(ValueError):
            endpoints(np.array([60]), q, q, keep, False)

    def test_invalid_inputs(self):
        for endpoints_, weight in [([-1, 0], np.nan), ([1, 0], .5), ([0, 0], .1),
                                   ([0, 1], 0.), ([0, 1], 1.), ([0, 2], .5), ([0, 0], np.inf)]:
            with self.assertRaises(ValueError):
                positions(np.zeros((2, 2)), np.array([endpoints_]), np.array([weight]))

    def test_published_comparisons(self):
        rows = records('interpolate')
        ref = {(x['clock'], x['axis'], x['shift_m']): x for x in records('frame_tie')}
        self.assertEqual(len(rows), 40)
        current = {(x['mode'], x['clock'], x['axis'], x['shift_m']): x for x in rows}
        self.assertEqual(len(current), 40)
        for (mode, clock, axis, shift), x in current.items():
            prior = ref[clock, axis, shift]
            self.assertEqual(sum(int(x[k]) for k in KINDS), int(x['slots']))
            self.assertEqual(x['midpoint'], prior['ties'])
            self.assertEqual(sum(int(x[k]) for k in KINDS[3:]), int(prior['matched_slots']))
            if mode != 'strict':
                self.assertEqual(x['usable'], prior['usable'])
            if mode in MODES[:2]:
                prefix = 'early' if mode == 'earlier' else 'late'
                self.assertEqual(x['events'], prior[prefix+'_event'])
                self.assertEqual(x['warned'], prior[prefix+'_warn'])
            self.assertEqual(int(x['matched_events'])-int(x['matched_original']),
                             int(x['added'])-int(x['removed']))
            self.assertEqual(int(x['paired_events'])-int(x['paired_original']),
                             int(x['paired_added'])-int(x['paired_removed']))
            self.assertLessEqual(int(x['common_quiet']), int(x['paired_quiet']))
            self.assertEqual(x['common_events'], current['strict' if mode == 'fallback' else mode,
                                                          clock, axis, shift]['common_events'])
            if axis == 'control':
                n = [int(current[mode, clock, 'along', m]['common_events']) for m in ('25', '-25')]
                self.assertEqual(n[0]-n[1], int(x['contrast']))
                original = current['earlier', clock, axis, shift]
                diff = int(x['contrast'])-int(original['contrast'])
                self.assertAlmostEqual(float(x['pooled_pp']), 100*diff/int(x['scheduled']))
                self.assertEqual(sum(int(x[k]) for k in ('higher', 'lower', 'tied')), 9)
