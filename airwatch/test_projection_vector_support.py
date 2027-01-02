"""Check sign support and projected coverage independently of the archived evidence."""
from fractions import Fraction
from itertools import product
from pathlib import Path
import unittest

from .projection_vector_support import (TABLE, WIDTHS, Result, classify, lines, read, sensitivity,
                                        summarize, width_lines, widths)


class ClosedEndpoints(unittest.TestCase):
    def test_exact_grid(self):
        for i, j in product(range(-120, 121), range(81)):
            e, w = Fraction(i, 2), Fraction(j, 2)
            result = classify(e, w)
            self.assertEqual(result.point == 'B', -25 < e < 25)
            self.assertEqual(result.right == result.left == 'P', abs(e)+w < 25)
            self.assertEqual(result.missed, not e+25-w <= 25 <= e+25+w)
            self.assertEqual(result.missed, not e-25-w <= -25 <= e-25+w)
            self.assertEqual(result.right == 'Z', abs(e+25) <= w)
            self.assertEqual(result.left == 'Z', abs(e-25) <= w)
            self.assertEqual(result.wide, w >= 25)
            self.assertEqual(result.left, classify(-e, w).right)

    def test_boundary_and_magnitude(self):
        self.assertEqual(classify(0, 25), Result('B', 'Z', 'Z', True, False))
        self.assertEqual(classify(10, 15), Result('B', 'P', 'Z', False, False))
        self.assertEqual(classify(-25, 0), Result('L', 'Z', 'P', False, True))
        self.assertEqual(classify(12, 12), Result('B', 'P', 'P', False, False))
        self.assertEqual(classify(15, 5), Result('B', 'P', 'P', False, True))
        self.assertEqual(classify(50, 20), Result('R', 'P', 'N', False, True))

    def test_invalid(self):
        for v in [(1, -1), (0, 1, 0), (float('nan'), 0), (1, float('inf')), (1, 1, -4)]:
            with self.assertRaises(ValueError):
                classify(*v)


class PublishedIntervals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read(TABLE)
        cls.summary = read(WIDTHS)
        cls.data = summarize(cls.rows)
        cls.values = widths(cls.summary, cls.data[0])
        cls.doc = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_SUPPORT.md').read_text(
            encoding='utf8')

    def test_tabulated_frequencies(self):
        actual = [r for r in self.doc.splitlines() if r.startswith('| ') and r.split('|')[1].strip()
                  not in ('Delay (s)', 'Passage')]
        self.assertEqual(actual, [*lines(self.data), *width_lines(self.values)])
        self.assertEqual((len(self.rows), len(self.summary)), (106, 6))
        pooled, controls, groups = self.data
        self.assertEqual(sensitivity(groups), (0, 0, 0, 0, 0))
        for d, n, p in ((0, 3839, 1269), (4, 3826, 2494), (8, 3657, 3208)):
            for rule in ('nominal', 'wider'):
                c = pooled[d, rule]
                self.assertEqual((c['scheduled'], c['n'], c['point']), (5280, n, p))
                self.assertEqual((c['wide'], c['point_wide'], c['both']), (n, p, 0))
                self.assertEqual(c['n'], sum(g[d, rule]['n'] for g in groups))
                self.assertGreater(self.values[d, rule][0], 25)
        end = pooled[8, 'nominal']
        self.assertEqual(tuple(end[f] for f in ('rp', 'rn', 'lp', 'ln', 'miss')), (809, 76, 993, 0, 126))
        self.assertEqual(end['n']-end['rp']-end['lp'], 1855)
        self.assertEqual(controls[8, 'nominal']['miss'], 94)
        self.assertEqual(controls[8, 'wider']['miss'], 81)

    def test_width_summary(self):
        for d, low, mid in ((0, 56.075, 143.643), (4, 31.240, 65.096), (8, 27.981, 36.606)):
            self.assertEqual(self.values[d, 'nominal'], (low, mid))
        for change in (dict(delay='8'), dict(rule='wider'), dict(minimum_m='24.999'),
                       dict(median_m='nan'), dict(minimum_m='56.125'), dict(n='3838')):
            with self.assertRaises(ValueError):
                widths([dict(self.summary[0], **change), *self.summary[1:]], self.data[0])
        with self.assertRaises(ValueError):
            widths(self.summary[:-1], self.data[0])

    def test_fail_inconsistent_cells(self):
        for bad in (self.rows[:-1], self.rows*2):
            with self.assertRaises(ValueError):
                summarize(bad)
        for change in (dict(n='0'), dict(rp='0'), dict(rn='79'), dict(both='1'), dict(wide='1'),
                       dict(point='26'), dict(row='10'), dict(miss_both='1'), dict(control_warn='2')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                summarize([dict(self.rows[0], **change), *self.rows[1:]])


if __name__ == '__main__':
    unittest.main()
