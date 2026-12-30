"""Boundary checks for common translation and exposure sensitivity."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_alignment import ARMS, BUDGETS, contrasts, events, extremes


class Alignment(unittest.TestCase):
    def test_decision_boundary(self):
        # Rows: control then four injection arms. Columns: four windows.
        x = np.array([[4., 3.99, 3.99, 6.]]+[[6., 6., 5.99, 10.]]*4)
        support = np.ones_like(x, bool)
        active, quiet, warned = events(x, x, support, 1.)
        np.testing.assert_array_equal(active[0], [False, False, False, True])
        np.testing.assert_array_equal(active[1], [False, True, False, False])
        self.assertFalse(quiet[1, 0])
        self.assertTrue(warned[1, 1])
        self.assertTrue(warned[0, 3])
        for b in (-1., 5., np.nan):
            with self.assertRaises(ValueError):
                events(x, x, support, b)
        support[0, 0] = False
        with self.assertRaises(ValueError):
            events(x, x, support, 1.)

    def test_rotated_vectors(self):
        # A common offset can attain either extreme separately.
        x = np.array([[2.4, 3.2], [0., 6.], [3.3, 4.4], [6., 8.], [-3., -4.]])
        scores = np.linalg.norm(x, axis=1)
        for radius in BUDGETS:
            direction = x/scores[:, None]
            shifts = np.vstack([radius*direction, -radius*direction])
            values = np.linalg.norm(x[:, None]+shifts[None], axis=-1)
            truth = values >= 5.-1.e-12
            truth[1:] &= ~truth[:1]
            flags, _, _ = events(scores, scores, np.ones(5, bool), radius)
            np.testing.assert_array_equal(flags, truth.all(axis=1))

    def test_missing_and_mismatched_selection(self):
        mask = np.array([[3, 7, 0, 3], [3, 3, 0, 12], [3, 7, 0, 3],
                         [3, 7, 0, 3], [3, 7, 0, 3]], 'u1')
        x = np.array([[2., 4., np.nan, 3.]]+[[7., 8., np.nan, 6.]]*4)
        slots = np.array([[61, 90, -1, -1], [62, 90, 120, -1], [-1]*4, [301, 330, 360, 390]])
        delta = np.stack([x, x*0.], axis=-1)
        r = extremes(mask, delta, np.array([0, 2, 3]), slots, np.array([0, 2, 3]))
        np.testing.assert_array_equal(r['matched'][1], [1, 0, 0])
        np.testing.assert_array_equal(r['low_slots'][1, 0], slots[0])
        np.testing.assert_array_equal(r['high_slots'][0, 0], slots[1])
        self.assertTrue((r['high_slots'][1, 1:] == -2).all())
        self.assertTrue(np.isnan(r['low'][1, 1:]).all())
        baseline = contrasts(r, 0.)
        self.assertTrue(baseline['nominal'][1, 0])
        self.assertFalse(baseline['joint'][1, 0])
        self.assertFalse(baseline['timing_support'][1, 2])
        self.assertTrue(baseline['joint'][2, 0])
        self.assertTrue(contrasts(r, 1.)['control_margin_only'][2, 0])
        mask[0, 2] = 3
        with self.assertRaises(ValueError):
            extremes(mask, delta, np.array([0, 2, 3]), slots, np.array([0, 2, 3]))

    def test_loss_reasons(self):
        base = np.array([[4., 3., 4., 3.]]+[[7., 5., 5., 6.]]*4)
        counts = np.ones(base.shape, int)
        flags = contrasts(dict(base=base, low=base, high=base, total=counts, matched=counts), 1.)
        for k, field in enumerate(('control_margin_only', 'warning_margin_only', 'both_margins', 'joint')):
            np.testing.assert_array_equal(flags[field][1], np.eye(4, dtype=bool)[k])

    def test_figure(self):
        from .projection_alignment_figure import series
        self.assertEqual(series(), [(756, (733, 643, 565, 445)), (920, (826, 592, 417, 172)),
                                    (10346, (10319, 10205, 10081, 9692))])

    def test_published_results(self):
        folder = Path(__file__).resolve().parents[1]/'docs/metrics'
        def key(r):
            return r['profile'], r['clock'], r['axis'], int(r['shift_m'])
        with (folder/'projection_jitter.csv').open(encoding='utf8') as f:
            earlier = {key(r): r for r in csv.DictReader(f)}
        with (folder/'projection_alignment.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        observed = {(key(r), float(r['budget'])): r for r in rows}
        self.assertEqual(len(observed), len(rows))
        self.assertEqual(len(rows), len(ARMS)*len(BUDGETS)*4)
        for idx, ref in earlier.items():
            previous = int(ref['varying_all'])
            for b in BUDGETS:
                r = observed[idx, b]
                for x, y in [('scheduled', 'scheduled'), ('choices', 'combinations'), ('nominal', 'at_zero'),
                             ('timing_only', 'varying_all'), ('timing_support', 'varying_support')]:
                    self.assertEqual(r[x], ref[y])
                n = int(r['joint'])
                if b == 0:
                    self.assertEqual(n, previous)
                    self.assertEqual(r['translation_only'], r['nominal'])
                self.assertLessEqual(n, min(int(r['translation_only']), previous))
                self.assertLessEqual(int(r['translation_only']), int(r['nominal']))
                self.assertEqual(int(r['lost']), int(r['timing_only'])-n)
                self.assertEqual(int(r['lost']), sum(int(r[k]) for k in
                                 ('control_margin_only', 'warning_margin_only', 'both_margins')))
                previous = n
