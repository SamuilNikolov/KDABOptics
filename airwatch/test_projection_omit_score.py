"""Numerical and aggregate checks of the interaction between shifts and image timing."""
from itertools import product
import unittest

from .projection_omit_score import TABLE, components, pattern, read, summarize


class ScoreTests(unittest.TestCase):
    def test_identity_for_signed_motion_and_displacement(self):
        points = list(product((-3, 0, 3), (-4, 0, 4)))
        for a, b, delta in product(points, repeat=3):
            x, y = [tuple(p+q for p, q in zip(v, delta)) for v in (a, b)]
            c, i, d = components(a, b, x, y)
            self.assertEqual(c+i, d)
            self.assertEqual(i, 2*((b[0]-a[0])*delta[0]+(b[1]-a[1])*delta[1]))
            self.assertEqual(components(b, a, y, x), (-c, -i, -d))
            u, v = [tuple(p-q for p, q in zip(w, delta)) for w in (a, b)]
            self.assertEqual(components(a, b, u, v)[1], -i)

    def test_threshold_and_projection_change(self):
        a, b = (-1, 0), (0, 0)
        self.assertEqual(pattern(a, b, (4, 0), (5, 0)),
                         ('QW', 'negative', 'positive', 'interaction', 'positive'))
        self.assertEqual(pattern(a, b, (-5, 0), (-4, 0)),
                         ('WQ', 'negative', 'negative', 'interaction', 'negative'))
        # A common displacement in image coordinates is essential.
        with self.assertRaises(ValueError):
            components(a, b, (4, 0), (5.01, 0))

    def test_paired_score_changes(self):
        rows = summarize(read(TABLE))
        for arm, direction, counts in [('forward', 'positive', (6587, 533, 215, 182, 186)),
                                       ('rear', 'negative', (6121, 999, 144, 121, 123))]:
            d = rows[arm]
            opposite = 'negative' if direction == 'positive' else 'positive'
            self.assertEqual([d['change_'+direction], d['change_'+opposite], d['flip_interaction_'+direction],
                              d['flip_reinforce'], d['flip_larger_interaction']], list(counts))
            self.assertEqual([d['interaction_'+direction], d['interaction_'+opposite],
                              d['interaction_zero']], [7115, 5, 2410])
            self.assertEqual(d['flip_interaction_'+opposite], 0)
            self.assertEqual(d['flip_change_'+direction], d['QW']+d['WQ'])
            self.assertEqual(d['change_zero'], 2410)

    def test_corruption(self):
        rows = read(TABLE)
        k = next(i for i, r in enumerate(rows) if r['decisions'] == 'QW' and r['control'] == 'negative')
        for change in (dict(interaction='negative'), dict(decisions='WQ'), dict(larger='control'),
                       dict(change='zero'), dict(windows=2), dict(shift='other')):
            with self.assertRaises(ValueError):
                summarize(rows[:k]+[dict(rows[k], **change)]+rows[k+1:])
        for variant in (rows[1:], rows+rows[:1]):
            with self.assertRaises(ValueError):
                summarize(variant)
