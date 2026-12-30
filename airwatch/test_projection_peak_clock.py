"""Direct enumeration of possible common offsets and reconciliation to the parent study."""
import csv
from itertools import product
from pathlib import Path
import unittest

import numpy as np

from .projection_peak_clock import SCOPES, compare, extrema, group_curves
from .projection_peak_interval import FIELDS


def rows(study):
    with (Path(__file__).resolve().parents[1]/f'docs/metrics/projection_peak_{study}.csv').open() as source:
        return list(csv.DictReader(source))


class PeakClockTest(unittest.TestCase):
    def test_exhaustive(self):
        # Every binary decision sequence for four encounters and two possible offsets.
        passage = np.array([3, 3, 8, 8])
        ids = [[0]*4, passage.tolist(), list(range(4)), list(range(4))]
        for sequence in product((False, True), repeat=8):
            x = np.array(sequence).reshape(4, 1, 2)
            result = group_curves(np.ones((4, 1), bool), x, passage)
            for scope, groups in zip(SCOPES, ids, strict=True):
                labels = sorted(set(groups))
                counts = []
                for offsets in product((0, 1), repeat=len(labels)):
                    times = dict(zip(labels, offsets, strict=True))
                    counts.append(sum(int(x[i, 0, times[g]]) for i, g in enumerate(groups)))
                d = extrema(result[scope], 0, True)
                self.assertEqual((d['low'], d['high']), (min(counts), max(counts)))
                self.assertEqual(d['nominal'], counts[0])
                self.assertEqual(d['meets_limit'], 'all' if max(counts) == 0 else
                                 'none' if min(counts) else 'some')

    def test_opposing_changes(self):
        eligible = np.array([[True, True], [False, False]])
        response = np.array([[[1, 0], [0, 1]], [[0, 0], [0, 0]]], bool)
        curves = group_curves(eligible, response, np.array([1, 2]))
        for key in SCOPES:
            d = extrema(curves[key], 1, False)
            self.assertEqual((d['low'], d['high']), (0, 2) if key == 'replay' else (1, 1))
            self.assertIsNone(d['meets_limit'])
            self.assertEqual(d['contributing'], 2 if key == 'replay' else 1)

    def test_limit_and_empty(self):
        for counts, expected in [([1, 1], 'all'), ([1, 2], 'some'), ([2, 2], 'none')]:
            self.assertEqual(extrema(np.array([[20, *counts]]), 0, True)['meets_limit'], expected)
        x = extrema(np.zeros((1, 3), int), 1, True)
        self.assertIsNone(x['meets_limit'])
        self.assertIsNone(x['low_pct'])
        self.assertEqual(x['contributing'], 0)

    def test_bad_support(self):
        code = np.ones((1, 2, 3, 3), 'u1')
        flags = np.zeros((1, 2, len(FIELDS)), 'u1')
        with self.assertRaises(ValueError):
            compare(code, flags, np.array([1]), 1, True)
        flags[..., FIELDS.index('eligible_all')] = 1
        flags[..., FIELDS.index('never')] = 1
        result, _ = compare(code, flags, np.array([1]), 1, True)
        self.assertEqual(result['passage']['eligible'], 2)
        code[0, 1, 2, 2] = 2
        with self.assertRaises(ValueError):
            compare(code, flags, np.array([1]), 1, True)
        with self.assertRaises(ValueError):
            group_curves(np.zeros((1, 1), bool), np.ones((1, 1, 2), bool), np.array([1]))
        for x in ([[1, 2]], [[1, -1]], [[1]]):
            with self.assertRaises(ValueError):
                extrema(np.array(x), 0, False)

    def test_tables(self):
        def key(x):
            return tuple(x[name] for name in ('clock', 'rule', 'axis', 'shift_m', 'start_ms'))
        records = rows('clock')
        current = {(key(x), x['scope']): x for x in records}
        self.assertEqual(len(records), 320)
        self.assertEqual(len(current), 320)
        for ref in rows('interval'):
            lo = hi = int(ref['nominal_on_eligible'])
            for group, n in zip(SCOPES, (1, 9, 55, 5280), strict=True):
                x = current[key(ref), group]
                self.assertEqual(int(x['groups']), n)
                self.assertEqual(x['eligible'], ref['eligible_all'])
                self.assertEqual(x['nominal'], ref['nominal_on_eligible'])
                self.assertLessEqual(int(x['low']), lo)
                self.assertGreaterEqual(int(x['high']), hi)
                lo, hi, den = int(x['low']), int(x['high']), int(x['eligible'])
                self.assertAlmostEqual(float(x['low_pct']), 100*lo/den, places=5)
                self.assertAlmostEqual(float(x['high_pct']), 100*hi/den, places=5)
                target = 'all' if 20*hi <= den else 'none' if 20*lo > den else 'some'
                self.assertEqual(x['meets_limit'], target if x['axis'] == 'control' else '')
            self.assertEqual(lo, int(ref['persistent']))
            self.assertEqual(hi, lo+int(ref['variable']))
