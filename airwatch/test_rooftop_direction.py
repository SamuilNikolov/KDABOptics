"""Reproduce the two-axis comparison under identical optical selection."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import product
from pathlib import Path
import unittest

from .rooftop_direction import summarize, window
from .rooftop_paired import compare, load
from .rooftop_projection import camera, project_pair


EXAMPLES = Path(__file__).resolve().parents[1]/'docs/examples'
FILES = tuple(EXAMPLES/('synthetic_'+s+'.json') for s in (
    'rooftop_v2', 'timing_sources', 'rooftop_projection', 'rooftop_landmarks'))


def samples(mask, warn=False):
    pair = ((Fraction(5 if warn else 0), Fraction(0)), (Fraction(0), Fraction(0)))
    return {bit: pair for bit in range(4) if mask & (1 << bit)}


def three(c, f, r):
    return window(dict(control=c, forward=f, right=r), 1000)


class DirectionTests(unittest.TestCase):
    def setUp(self):
        self.manifest, self.sources, self.outcomes, self.survey = map(load, FILES)
        self.row = self.outcomes['entries'][0]
        self.view = camera(self.outcomes['cameras']['test-camera'], self.manifest['segments'][0]['geometry'])

    def audit(self):
        return compare(self.manifest, self.sources, self.outcomes,
                       landmarks=self.survey)['paired']['development']['direction']

    def test_east_north_handedness_and_perspective(self):
        for course, right in [([1, 0], (0, -25)), ([0, 1], (25, 0)), ([-1, 0], (0, 25)),
                              ([0, -1], (-25, 0)), ([.6, .8], (20, -15))]:
            shifted = project_pair(dict(key='point', enu_m=[40, 1020, 35], course_en=course),
                                   self.view, Counter(), include_right=True)
            east, north = right
            self.assertEqual(shifted['right'], (960+Fraction(8000*(30+east), 1000+north),
                                                540-Fraction(40000, 1000+north)))
        counts = Counter()
        point = dict(key='point', enu_m=[585, 5020, 55], course_en=[0, 1])
        p = project_pair(point, self.view, counts, include_right=True)
        self.assertIsNone(p['right'])
        self.assertIsNotNone(p['forward'])
        self.assertEqual(counts['right_outside'], 1)

    def test_constructed_camera(self):
        saved = deepcopy(self.outcomes)
        result = self.audit()
        self.assertEqual(saved, self.outcomes)
        self.assertEqual((result['common_matched'], result['common_quiet'], result['common_warned']),
                         (2, 1, 1))
        self.assertEqual(result['by_direction']['right'], dict(matched=3, gain=0, loss=1, quiet=2,
                         gain_outside_common=0, gain_pct_quiet=0))
        self.assertEqual(result['gains_on_common_quiet'], dict(neither=0, forward_alone=1,
                                                             right_alone=0, both=0))
        self.assertEqual(result['right_minus_forward_pp_common_quiet'], -100)
        self.assertAlmostEqual(result['right_minus_forward_pp_scheduled']['pooled'], -100/3)
        # The rightward copy must use the supplied report, never a separately supplied position.
        self.row['positions'][0]['right'] = [0, 0, 0]
        with self.assertRaises(ValueError):
            self.audit()

    def test_all_membership_patterns(self):
        cache = {(i, state): samples(i, state) for i in range(16) for state in (True, False)}
        for a, b, d in product(range(16), repeat=3):
            out = three(cache[a, False], cache[b, True], cache[d, True])
            self.assertEqual(out['forward_gain'], a == b and a.bit_count() >= 2)
            self.assertEqual(out['right_gain'], a == d and a.bit_count() >= 2)
            self.assertEqual(out['both'], a == b == d and a.bit_count() >= 2)
            self.assertEqual(out['common_quiet'], out['both'])

    def test_warning_cells(self):
        for c, f, r in product((False, True), repeat=3):
            row = three(samples(5, c), samples(5, f), samples(5, r))
            self.assertEqual(row['common_warned'], c)
            self.assertEqual(row['common_quiet'], not c)
            self.assertEqual(row['forward_alone'], f and not (c or r))
            self.assertEqual(row['right_alone'], r and not (c or f))
            self.assertEqual(row['neither'], not (c or f or r))
            self.assertEqual(row['both'], f and r and not c)
            self.assertEqual(row['right_loss'], c and not r)

    def test_gains_without_common_support(self):
        a = three(samples(3), samples(3, True), samples(5, True))
        b = three(samples(7), samples(3, True), samples(7, True))
        rows = [('flight', 'session', a+b)]
        result = summarize(rows, dict(matched=1, gain=1, loss=0, both_quiet=0), 5, Counter())
        self.assertEqual(result['common_quiet'], 0)
        self.assertIsNone(result['right_minus_forward_pp_common_quiet'])
        for arm in ('right', 'forward'):
            self.assertEqual(result['by_direction'][arm]['gain_outside_common'], 1)
            self.assertEqual(result['by_direction'][arm]['gain_pct_quiet'], 100)

    def test_group_weighting(self):
        a = three(samples(3), samples(3), samples(3, True))
        rows = [('flight', 'session', a), ('flight', 'session', a),
                ('other', 'last', Counter()), ('last', 'last', Counter())]
        result = summarize(rows, dict(matched=2, gain=0, loss=0, both_quiet=2), 4, Counter())
        rates = result['right_minus_forward_pp_scheduled']
        self.assertAlmostEqual(rates['pooled'], 100*2/12)
        self.assertAlmostEqual(rates['equal_flight'], 100/9)
        self.assertAlmostEqual(rates['equal_session'], 100/6)
        self.assertEqual(result['right_minus_forward_pp_common_quiet'], 100)

    def test_unavailable_course_preserves_control(self):
        for item in self.row['positions']:
            if item is not None:
                item['course_en'] = None
        for item in self.row['windows']:
            item['forward'].update(mask=0, frames=[None]*4, score=None)
        result = self.audit()
        self.assertEqual(result['right_pairs'], 0)
        self.assertEqual(result['right_outside'], 0)
        self.assertEqual(result['scheduled'], 3)
        self.assertIsNone(result['by_direction']['right']['gain_pct_quiet'])
        self.assertEqual(result['right_minus_forward_pp_scheduled']['pooled'], 0)
