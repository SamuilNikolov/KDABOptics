"""Public window counts, exact clock cells and tie reconciliation."""
from itertools import combinations
from pathlib import Path
import unittest

from .projection_frame_support import ARMS, RADII, check, read, ticks
from .rooftop_interval import partition


class FrameSupportTest(unittest.TestCase):
    def test_exact_grid(self):
        # 30,000 units/s. The four queries span the four residues modulo one frame.
        queries = (6000, 6750, 7500, 8250)
        grid = range(4000, 10001, 1000)
        tested = 0
        for n in range(1, len(grid)+1):
            for times in combinations(grid, n):
                for radius in RADII:
                    parts = partition(times, queries, (12000,)*4, lock=0, tolerance=1500,
                                      start=-30*radius, end=30*radius)
                    def nearest(t):
                        return min(((abs(x-t), i) for i, x in enumerate(times)
                                    if abs(x-t) <= 1500), default=(0, -1))[1]
                    observed = {tuple(nearest(q+125*j) for q in queries) for j in ticks(radius)}
                    self.assertEqual(observed, {p.slots for p in parts})
                    tested += 1
        self.assertEqual(tested, 635)
        self.assertEqual([max(ticks(r)) for r in RADII], [0, 1, 3, 5, 6])
        for bad in (-1, 26, 0.1, True):
            with self.assertRaises(ValueError):
                ticks(bad)

    def test_published_comparisons(self):
        parent = read('projection_retiming')
        cells = check(read('projection_frame_support'), parent)
        self.assertEqual(len(cells), len(ARMS)*len(RADII))
        for r, remaining, fixed in zip(RADII, (920, 884, 875, 830, 828), (920, 523, 348, 0, 0)):
            comparison = cells['along', 25, r]
            sub = comparison['same', '2+']
            self.assertEqual((sub['nominal'], sub['persistent'], sub['all_fixed']), (fixed,)*3)
            self.assertEqual(sum(v['persistent'] for (_, n), v in comparison.items()
                                 if n != '2+'), remaining)
        one = cells['along', 25, 1]['same', '0']
        self.assertEqual((one['nominal'], one['persistent'], one['new_control'], one['quiet']),
                         (397, 361, 2, 34))
        late, = [v for v in read('projection_frame_tie') if
                 (v['axis'], v['clock'], v['shift_m']) == ('along', 'shared', '25')]
        self.assertEqual(int(late['tick_diff']), 0)
        self.assertEqual(int(late['removed_event']), one['nominal']-one['persistent'])
        self.assertEqual(int(late['late_event']), 884+int(late['added_event']))
        wide = cells['along', 25, 25]
        self.assertEqual((wide['same', '0']['persistent'], wide['same', '1']['persistent'],
                          wide['changed', '0']['persistent']), (825, 2, 1))

    def test_corrupt_summary(self):
        parent = read('projection_retiming')
        for field in ('nominal', 'persistent', 'all_fixed', 'affected_passages', 'pooled_pct'):
            rows = read('projection_frame_support')
            sub, = [v for v in rows if (v['axis'], v['shift_m'], v['fixed'], v['radius_ms']) ==
                    ('along', '25', '2+', '1')]
            sub[field] = '1'
            with self.assertRaises(ValueError):
                check(rows, parent)
        rows = read('projection_frame_support')
        for malformed in (rows[:-1], [*rows, rows[0]]):
            with self.assertRaises(ValueError):
                check(malformed, parent)

    def test_paper_counts(self):
        body = (Path(__file__).resolve().parents[1]/'paper/sections/results.tex').read_text(encoding='utf8')
        cells = check(read('projection_frame_support'), read('projection_retiming'))
        small = cells['along', 25, 1]
        self.assertEqual(sum(small['changed', str(k)]['nominal'] for k in range(5)), 0)
        n = sum(small['same', str(k)]['nominal'] for k in range(5))
        switched = small['same', '0']
        lost = switched['nominal']-switched['persistent']
        self.assertEqual(small['same', '2+']['persistent'] + switched['nominal'], n)
        self.assertIn(f"{lost} of {n} new forward warnings failed to persist", body)
        wide = cells['along', 25, 25]['same', '0']
        self.assertIn(f"In {wide['persistent']} of these windows the reports stayed the same "
                      "but no pair stayed fixed", body)
