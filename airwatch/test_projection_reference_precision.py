"""Verify the decisions using exact endpoints and reproduce the aggregate comparisons."""
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path
import unittest

from .projection_reference_precision import (BUDGETS, RADII_CM, TABLE, classify, omission_range,
                                             rates, read, record, summarize)


def direct(measured, lo, hi):
    # Absolute error is convex. Test endpoints and the minimum on the interval.
    if max(abs(lo), abs(hi)) <= 5:
        relation = 'within'
    elif lo > 5 or hi < -5:
        relation = 'outside'
    else:
        relation = 'unresolved'

    def winner(e):
        target = measured-e
        if abs(measured-target) == abs(target):
            return 'tie'
        return 'measured' if abs(measured-target) < abs(target) else 'zero'

    a, b = map(winner, (lo, hi))
    return relation, a if a == b else 'unresolved'


class FixedComparison(unittest.TestCase):
    def test_closed_tolerance_strict_win(self):
        for s in (-1, 1):
            self.assertEqual(classify(s*10, s*4, 1, 100), ('within', 'unresolved'))
            self.assertEqual(classify(s*10, s*6, 1, 100), ('unresolved', 'unresolved'))
            self.assertEqual(classify(s*10, s*5, 1, 0), ('within', 'tie'))
            self.assertEqual(classify(s*10, s*7, 1, 100), ('outside', 'zero'))
            self.assertEqual(classify(s*10, s*3, 1, 100), ('within', 'measured'))
        self.assertEqual(classify(0, 0, 1, 500), ('within', 'tie'))
        self.assertEqual(classify(0, 0, 1, 501), ('unresolved', 'tie'))

    def test_same_reference_used_for_both_errors(self):
        # A reference error that pushes one estimate away from the target
        # can move the other in the same direction. Do not mix endpoints.
        self.assertEqual(classify(2, -4, 1, 200), ('unresolved', 'measured'))
        self.assertEqual(classify(2, 0, 1, 100), ('within', 'unresolved'))
        self.assertEqual(classify(2, 0, 1, 50), ('within', 'measured'))

    def test_radius_and_displaced_centers(self):
        # Bearings (3/5, ±4/5) give ratio 3/5. Moving both reference
        # centers along their own normals attains the endpoints.
        bearings = ((Q(3, 5), Q(4, 5)), (Q(3, 5), Q(-4, 5)))
        length = sum(x for x, _ in bearings)
        rho = Q(3, 5)
        for s in (-1, 1):
            displacements = [(-s*y*rho, s*x*rho) for x, y in bearings]
            offsets = [x*v-y*u for (x, y), (u, v) in zip(bearings, displacements, strict=True)]
            self.assertEqual(sum(offsets)/length, s)
        error, ratio = 4, length/2
        self.assertEqual(classify(12, error, ratio, 60), direct(12, 3, 5))
        self.assertEqual(classify(12, error, ratio, 120), direct(12, 2, 6))
        self.assertEqual(classify(12, error, ratio, 60), ('within', 'measured'))
        self.assertEqual(classify(12, error, ratio, 120), ('unresolved', 'unresolved'))

    def test_exact_grid_and_nested_decisions(self):
        self.assertEqual(BUDGETS, tuple(sorted({r*k for r in RADII_CM for k in (1, 2)})))
        for ratio in (Q(1), Q(3, 5), Q(1, 10)):
            for measured in (-16, -5, -1, 0, 1, 5, 16):
                for i in range(-24, 25):
                    error, last = Q(i, 2), None
                    for budget in BUDGETS:
                        half = Q(budget, 100)/ratio
                        observed = classify(measured, error, ratio, budget)
                        self.assertEqual(observed, direct(measured, error-half, error+half))
                        if last:
                            for old, new in zip(last, observed, strict=True):
                                self.assertIn(new, (old, 'unresolved'))
                        last = observed

    def test_invalid_budget_or_direction(self):
        for args in ((1, 0, 1, -1), (1, 0, 1, True), (1, 0, 0, 0), (1, 0, 1.01, 0),
                     (False, 1, 1, 50), (1, float('nan'), 1, 0), (float('inf'), 0, 1, 50)):
            with self.assertRaises(ValueError):
                classify(*args)


    def test_intersection_is_recorded_per_measurement(self):
        counts = Counter()
        # A small estimate favoring zero, and an accurate ranking outside tolerance.
        for measured, error in ((1, 2), (25, 6)):
            record(counts, measured, error, 1)
        self.assertEqual([counts[0, k] for k in ('within', 'measured', 'both')], [1, 1, 0])
        record(counts, 8, 1, 1)
        self.assertEqual([counts[0, k] for k in ('within', 'measured', 'both')], [2, 2, 1])


def row(*values):
    return '| '+' | '.join(f'{v:,}' if type(v) is int else str(v) for v in values)+' |'


class PrecisionCounts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read(TABLE)
        cls.totals, cls.cells = summarize(cls.rows)
        folder = Path(__file__).resolve().parents[1]/'docs'
        cls.text = (folder/'PROJECTION_REFERENCE_PRECISION.md').read_text(encoding='utf8')

    def test_schedules_and_known_controls(self):
        self.assertEqual(len(self.rows), 360)
        for arm, n in zip(('control', 'forward', 'right', 'left'), (602, 1098, 3839, 3839), strict=True):
            c = self.totals[arm, 0]
            self.assertEqual((c['scheduled'], c['unusable'], c['warn']), (5280, 1441, n))
            self.assertEqual(c['within'], n-96)
            self.assertIn(row(arm.title(), *(c[k] for k in
                              ('quiet', 'warn', 'within', 'measured', 'zero', 'both'))), self.text)
            for budget in BUDGETS:
                d = self.totals[arm, budget]
                self.assertEqual((d['outside'], d['tie']), (96, 0))
                self.assertEqual(self.cells[2, arm, budget]['outside'], 96)
                if budget <= 200:
                    self.assertEqual((d['within'], d['tol_open']), (n-96, 0))
                if budget >= 500:
                    self.assertEqual((d['within'], d['both']), (0, 0))

    def test_hypothetical_one_meter_and_omissions(self):
        for arm in ('control', 'forward', 'right', 'left'):
            for centers, budget in (('Centered', 100), ('All', 200)):
                c = self.totals[arm, budget]
                omitted = []
                for i in range(1, 10):
                    remaining = [self.cells[j, arm, budget] for j in range(1, 10) if j != i]
                    omitted.append(Q(100*sum(r['both'] for r in remaining), sum(r['scheduled'] for r in remaining)))
                self.assertEqual(omission_range(self.totals, self.cells, arm, budget), (min(omitted), max(omitted)))
                percentages = [f"{100*c['both']/c[d]:.2f}" for d in ('warn', 'scheduled')]
                span = f'{float(min(omitted)):.2f}–{float(max(omitted)):.2f}'
                self.assertIn(row(arm.title(), centers, c['measured'], c['zero'], c['rank_open'], c['both'],
                                  *percentages, span), self.text)
        self.assertEqual(rates(Counter(scheduled=5)), (None, 0))
        self.assertEqual(rates(Counter()), (None, None))

    def test_joint_decisions_and_unresolved_rankings(self):
        f, g = (self.totals['forward', k] for k in (0, 200))
        self.assertEqual((f['both'], g['both'], g['rank_open']), (995, 591, 411))
        self.assertEqual((f['measured']-g['measured'], f['zero']-g['zero']), (404, 7))
        self.assertEqual(rates(g), (Q(59100, 1098), Q(59100, 5280)))
        self.assertIn('404 originally favored the measurement and seven favored zero', self.text)
        for radius in RADII_CM:
            values = [self.totals[arm, 2*radius]['both'] for arm in ('control', 'forward', 'right', 'left')]
            self.assertIn(row(f'{radius/100:g}', *values), self.text)
        h = self.totals['forward', 400]
        self.assertEqual((h['within'], h['measured'], h['both']), (974, 50, 49))

    def test_bad_rows_and_nonmonotone_results_fail(self):
        for rows in (self.rows[:-1], self.rows+[self.rows[0]], [dict(self.rows[0], row=10)]+self.rows[1:],
                     [dict(self.rows[0], budget_cm=75)]+self.rows[1:],
                     [dict(self.rows[0], both=0)]+self.rows[1:]):
            with self.assertRaises(ValueError):
                summarize(rows)
        rows = [r.copy() for r in self.rows]
        # Valid margins for individual rows, but decisions previously lost reappear.
        small = next(r for r in rows if (r['row'], r['stream'], r['budget_cm']) == ('1', 'forward', '50'))
        small.update(measured=0, zero=0, both=0, rank_open=88)
        with self.assertRaises(ValueError):
            summarize(rows)


if __name__ == '__main__':
    unittest.main()
