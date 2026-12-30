"""Exact timestamp changes on small synthetic schedules, including isolated eligible times."""
import csv
from itertools import combinations, product
from pathlib import Path
import unittest

from .rooftop_interval import partition


def brute(times, q, receipt, lock, tol, offset4):
    if q is None:
        return None
    target = 4*q+offset4
    if not 4*lock <= target <= 4*receipt:
        return -1
    candidates = [(abs(4*t-target), i) for i, t in enumerate(times)
                  if lock <= t <= receipt and abs(4*t-target) <= 4*tol]
    return min(candidates, default=(0, -1))[1]


def at(parts, x):
    piece, = [v for v in parts if v.contains(x)]
    return piece.slots


class RooftopInterval(unittest.TestCase):
    def test_exhaustive(self):
        # All subsets of five exposures, including one before the lock.
        for n in range(6):
            for times in combinations(range(-1, 4), n):
                for q, r, tol in product(range(-1, 5), (0, 2, 4), (0, 1, 2)):
                    queries = (q, None, q+1)
                    receipts = (r, r, r+1)
                    parts = partition(times, queries, receipts, lock=0, tolerance=tol, start=-2, end=2)
                    for x in range(-8, 9):
                        expected = tuple(brute(times, y, z, 0, tol, x) for y, z in zip(queries, receipts))
                        self.assertEqual(at(parts, x), expected, (times, queries, receipts, tol, x))

    def test_tie_and_single_point(self):
        reg = partition([2, 5], [3, 5], [5, 6], lock=2, tolerance=3, start=-2, end=3)
        self.assertEqual(at(reg, 2), (0, 1))
        self.assertEqual(at(reg, 3), (1, 1))
        p = partition([2, 5], [3], [5], lock=2, tolerance=0, start=-2, end=3)
        self.assertEqual([x for x in range(-8, 13) if at(p, x) == (0,)], [-4])
        self.assertEqual(at(p, 8), (1,))
        self.assertEqual(at(p, 9), (-1,))

    def test_common_offset_irregular(self):
        def example(a):
            return partition([a+375, a+500, a+532], [a+500, None], [a+540, a+545],
                             lock=a+300, tolerance=50, start=-125, end=25)
        regions = example(0)
        self.assertEqual(example(10**18), regions)
        self.assertEqual(example(-10**18), regions)
        self.assertEqual([at(regions, 4*k) for k in (-125, 0, 25)], [(0, None), (1, None), (2, None)])
        gaps = [p for p in regions if p.slots == (-1, None)]
        self.assertEqual((gaps[0].left4, gaps[-1].right4), (-300, -200))
        self.assertEqual(at(regions, -240), (-1, None))
        self.assertEqual(at(regions, -300), (0, None))
        self.assertEqual(at(regions, -200), (1, None))

    def test_counts(self):
        path = Path(__file__).resolve().parents[1]/'docs/metrics/rooftop_interval.csv'
        with path.open(encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 4)
        counts = {}
        for r in rows:
            profile, clock = r.pop('profile'), r.pop('clock')
            n = {k: int(v) for k, v in r.items()}
            self.assertEqual(n['assignments'], n['replays']*37*12)
            self.assertEqual(n['assignments'], n['paired']+n['unmatched']+n['dropped'])
            self.assertEqual(n['differences'], 0)
            counts[profile, clock] = n
        for p in ('guarded', 'bundled'):
            self.assertEqual(counts[p, 'shared'], counts[p, 'late100'])
        self.assertEqual(sum(r['regions'] for r in counts.values()), 203840)
        self.assertEqual(sum(r['assignments'] for r in counts.values()), 9377280)

    def test_missing_and_invalid(self):
        args = dict(lock=0, tolerance=50, start=0, end=0)
        self.assertEqual(partition([], [0, None], [1, 1], **args)[0].slots, (-1, None))
        for times, queries, receipts in [([1, 1], [1], [2]), ([3, 1], [1], [2]),
                                         ([0], [1], [2, 3]), ([0], [1, 2], [4, 3]),
                                         ([0], [False], [2]), ([0], [], []), ([1.5], [1], [2])]:
            with self.assertRaises(ValueError):
                partition(times, queries, receipts, **args)
        for override in [dict(tolerance=-1), dict(start=1), dict(end=float('nan'))]:
            with self.assertRaises(ValueError):
                partition([1], [1], [2], **(args | override))
