"""Constructed checks for the 5 m tolerance in the proposed rooftop evaluation."""
from fractions import Fraction as Q
from itertools import product
import unittest

from . import rooftop_reference as r
from .rooftop_distance import estimate
from .test_rooftop_distance import NORTH
from .test_rooftop_first_sign import view


def measure(pairs=NORTH):
    reason, result = estimate(view(), pairs)
    if reason:
        raise AssertionError(reason)
    return result


class ReferenceTests(unittest.TestCase):
    def test_exact_threshold_and_one_sided_contact(self):
        eps = Q(1, 10**60)
        for t in (5, -5):
            self.assertEqual(r.resolve((t, t)), 'within')
            self.assertIsNone(r.resolve((t-eps, t+eps)))
        for interval in [(-5, 5), (-5, -3), (3, 5)]:
            self.assertEqual(r.resolve(interval), 'within')
        for interval in [(5, 7), (-7, -5), (-6, 6)]:
            self.assertIsNone(r.resolve(interval))
        for interval in [(5+eps, 7), (-7, -5-eps)]:
            self.assertEqual(r.resolve(interval), 'outside')
        for interval in [(2, 1), (False, 1), (4.0, 5)]:
            with self.assertRaises(ValueError):
                r.resolve(interval)

    def test_independent_of_report_positions_on_frozen_rays(self):
        changed = [(uv, (e+1000, n-30)) for uv, (e, n) in NORTH]
        a, b = measure(), measure(changed)
        self.assertNotEqual(a.distance, b.distance)
        # Camera at east 10. Either report stream gives the same reference error.
        for m in (a, b):
            for d, expected in [(3, 'within'), (4, 'boundary_with_radius'),
                                (7, 'boundary_with_radius'), (8, 'outside')]:
                refs = [((10+d, 100), 1), ((10+d, 120), 3)]
                self.assertEqual(r.assess(m, refs), expected)

    def test_unresolved_numerical_boundary(self):
        # Symmetric rays give exactly -5 in real arithmetic. Individual norms are irrational.
        pairs = [((1600, 1100), (15, 120)), ((600, 1100), (15, 120))]
        m = measure(pairs)
        self.assertLess(m.distance[0], -5)
        self.assertGreater(m.distance[1], -5)
        self.assertEqual(r.assess(m, [((15, 120), 0)]*2), 'boundary_without_radius')

    def test_no_trimming_or_substitution(self):
        m = measure()
        good = ((13, 120), 0)
        self.assertEqual(r.assess(m, [good, None]), 'missing_reference')
        for refs in ([good], [good]*3, [None, ((13, 120), -1)], [((True, 120), 1), None],
                     [good, ((13, 120), 0.1)]):
            with self.assertRaises(ValueError):
                r.assess(m, refs)

    def test_denominators(self):
        counts = dict(within=2, outside=1, boundary_with_radius=1, missing_reference=1)
        result = r.bounds(counts, entries=8, warnings=6, measurements=5)
        self.assertEqual(result['missing_estimate'], 1)
        for name, top, n in [('entry', 4, 8), ('warning', 4, 6), ('estimate', 4, 5),
                             ('complete_reference', 3, 4)]:
            self.assertEqual(result['per_'+name], dict(lower_count=2, upper_count=top, denominator=n))
        quiet = r.bounds({}, entries=1, warnings=0, measurements=0)
        self.assertEqual(quiet['per_entry']['upper_count'], 0)
        self.assertIsNone(quiet['per_warning'])
        self.assertIsNone(quiet['per_estimate'])
        missing = r.bounds(dict(missing_reference=1), entries=1, warnings=1, measurements=1)
        self.assertIsNone(missing['per_complete_reference'])
        self.assertEqual(missing['per_entry']['upper_count'], 1)

    def test_all_completions_of_small_samples(self):
        # One no-warning entry and one warning without a defined estimate accompany every sample.
        for states in product(r.STATES, repeat=4):
            counts = {k: states.count(k) for k in r.STATES}
            b = r.bounds(counts, entries=6, warnings=5, measurements=4)
            outcomes = [(1,) if k == 'within' else (0,) if k == 'outside' else (0, 1) for k in states]
            for name in ('per_entry', 'per_warning', 'per_estimate', 'per_complete_reference'):
                use = [i for i, k in enumerate(states) if name != 'per_complete_reference' or k != 'missing_reference']
                if not use:
                    self.assertIsNone(b[name])
                    continue
                totals = [sum(x[i] for i in use) for x in product(*outcomes)]
                self.assertEqual((min(totals), max(totals)), (b[name]['lower_count'], b[name]['upper_count']))

    def test_inconsistent_counts(self):
        for counts, n, w, m in [({'pass': 1}, 1, 1, 1), ({'within': True}, 1, 1, 1),
                                ({'outside': -1, 'within': 2}, 1, 1, 1), ({}, 0, 1, 0),
                                ({'within': 1}, 2, 0, 1), ({}, 2, 2, 1)]:
            with self.assertRaises(ValueError):
                r.bounds(counts, entries=n, warnings=w, measurements=m)
