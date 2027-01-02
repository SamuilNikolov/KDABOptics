"""Independent checks for the same-target comparison with an estimate of zero."""
from collections import Counter
from fractions import Fraction as Q
from itertools import combinations_with_replacement, product
import unittest

from . import rooftop_reference as r
from .test_rooftop_reference import measure
from .test_rooftop_distance import NORTH


def direct(d, e):
    """Compare absolute errors directly at one candidate target."""
    target = d-e
    measured, zero = abs(d-target), abs(target)
    return 'measured' if measured < zero else 'zero' if zero < measured else 'tie'


def possibilities(distance, interval):
    # Include zero and the midpoint. The estimates can tie at both
    # distance endpoints but differ inside (D in [-12, 0], e = -6).
    a, b = distance
    lo, hi = interval
    ds = {x for x in (a, Q(a+b, 2), 0, b) if a <= x <= b}
    es = {x for x in (lo, -5, 5, hi) if lo <= x <= hi}
    return {(abs(e) <= 5, direct(d, e)) for d, e in product(ds, es)}


class Ranking(unittest.TestCase):
    def test_exact_enclosures(self):
        distances = list(combinations_with_replacement((-12, -6, -2, 0, 2, 6, 12), 2))
        errors = list(combinations_with_replacement((-8, -6, -5, -3, -1, 0, 1, 3, 5, 6, 8), 2))
        for d, e in product(distances, errors):
            cases = possibilities(d, e)
            outcome = r.decide(d, e, has_radius=True)
            wins = {rank for _, rank in cases}
            expected = next(iter(wins)) if len(wins) == 1 else 'unresolved_with_radius'
            self.assertEqual(outcome.rank, expected, (d, e))
            self.assertEqual(outcome.possible_win, 'measured' in wins)
            self.assertEqual(outcome.possible_joint, (True, 'measured') in cases)
            self.assertEqual(outcome.tolerance == 'within', all(k for k, _ in cases))
            self.assertEqual(outcome.tolerance == 'outside', not any(k for k, _ in cases))
        self.assertEqual(len(distances)*len(errors), 1848)

    def test_strict_wins_and_exact_ties(self):
        eps = Q(1, 10**55)
        for s in (-1, 1):
            d = (10*s,)*2
            at = (5*s,)*2
            self.assertEqual(r.decide(d, at, has_radius=False), r.Decision('within', 'tie', False, False))
            for move, winner in ((eps, 'zero'), (-eps, 'measured')):
                x = (s*(5+move),)*2
                self.assertEqual(r.decide(d, x, has_radius=False).rank, winner)
        margin = r.decide((10, 10), (5, 6), has_radius=True)
        self.assertEqual(margin.rank, 'unresolved_with_radius')
        self.assertFalse(margin.possible_win)
        self.assertFalse(margin.possible_joint)
        self.assertEqual(r.decide((-eps, eps), (0, 0), has_radius=False).rank, 'unresolved_without_radius')
        self.assertEqual(r.decide((0, 0), (-8, 8), has_radius=True).rank, 'tie')

    def test_apply_the_radius_only_once(self):
        # The measured distance is -25 m. A center 10 m east of each ray
        # and a common 2 m radius give [-12,-8], entirely above -12.5.
        m = measure()
        refs = [((20, n), 2) for n in (100, 120)]
        observed = r.compare(m, refs)
        self.assertEqual(observed, r.Decision('outside', 'measured', True, False))
        doubled = r.compare(m, [((20, n), 4) for n in (100, 120)])
        self.assertEqual(doubled.rank, 'unresolved_with_radius')
        # One missing pair precludes evaluation even when the other is bounded.
        self.assertEqual(r.compare(m, [refs[0], None]).rank, 'missing_reference')

    def test_reference_error_can_be_fixed_while_ranking_changes(self):
        refs = [((14, n), 1) for n in (100, 120)]
        outcomes = []
        for distance in (0, 4, 8, 12):
            m = measure([(uv, (10+distance, n)) for uv, (_, n) in NORTH])
            self.assertEqual(m.reference_error([p for p, _ in refs], [1, 1]), (-5, -3))
            decision = r.compare(m, refs)
            self.assertEqual(decision.tolerance, 'within')
            outcomes.append(decision.rank)
        self.assertEqual(outcomes, ['tie', 'zero', 'unresolved_with_radius', 'measured'])

    def test_count_limits_use_the_intersection_on_each_measurement(self):
        # The first two cases have disjoint successes. The last two
        # have no reference, one with an exactly zero measurement.
        samples = [((1, 1), (2, 2)), ((25, 25), (6, 6)), ((-15, -15), (-1, 1)),
                   ((10, 10), (5, 6)), ((8, 8), (3, 5)), ((0, 0), None), ((20, 20), None)]
        decisions = Counter(r.decide(d, e, has_radius=True) for d, e in samples)
        result = r.summarize(decisions, entries=9, warnings=8, measurements=7)
        self.assertEqual(result['missing_estimate'], 1)
        self.assertEqual(result['counts']['within'], 3)
        ranking, joint = result['closer_than_zero'], result['within_and_closer']
        self.assertEqual(sum(ranking['counts'].values()), 7)
        self.assertEqual(ranking['counts']['missing_reference'], 2)
        for name, n in [('entry', 9), ('warning', 8), ('estimate', 7), ('complete_reference', 5)]:
            extra = int(n > 5)
            self.assertEqual(ranking['per_'+name], dict(lower_count=2, upper_count=3+extra, denominator=n))
            self.assertEqual(joint['per_'+name], dict(lower_count=1, upper_count=2+extra, denominator=n))

    def test_invalid_input_and_inconsistent_decisions(self):
        for d in ((3, 2), (True, 1), (1.0, 2)):
            with self.assertRaises(ValueError):
                r.decide(d, (1, 2), has_radius=False)
        with self.assertRaises(ValueError):
            r.decide((0, 0), (1, 2), has_radius=1)
        for item in (r.Decision('missing_reference', 'zero', False, False),
                     r.Decision('outside', 'measured', True, True),
                     r.Decision('within', 'measured', True, False),
                     r.Decision('within', 'tie', True, True)):
            with self.assertRaises(ValueError):
                r.summarize({item: 1}, entries=1, warnings=1, measurements=1)


if __name__ == '__main__':
    unittest.main()
