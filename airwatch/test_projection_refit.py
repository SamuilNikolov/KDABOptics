import unittest

import numpy as np

from .projection_refit import calibrate, classify, compare, omissions


class ProjectionRefit(unittest.TestCase):
    def setUp(self):
        self.seeds = np.array([0, 0, 1, 1, 2, 3, 4])
        self.allowed = np.ones(7, bool)
        self.scores = np.arange(14., dtype=float).reshape(7, 2)
        self.scores[2, 1] = 100.

    def test_held_seed_cannot_influence_cut(self):
        def fit():
            return calibrate(self.scores, self.seeds, 0, self.allowed)
        original = fit()
        self.assertEqual(original.indices, (2, 3, 4, 5, 6))
        self.assertEqual(original.cut, 100.)
        self.scores[:2] = 200.
        self.assertEqual(fit(), original)
        self.allowed[2] = False
        self.assertEqual(fit().cut, 13.)
        self.assertEqual(fit().n_scores, 8)
        self.scores[2] = 500.
        self.assertEqual(fit().cut, 13.)

    def test_training_evidence_must_span_all_four_seeds(self):
        self.scores[-1] = np.nan
        result = calibrate(self.scores, self.seeds, 0, self.allowed)
        self.assertIsNone(result.cut)
        self.assertEqual(result.n_seeds, 3)
        self.assertNotIn(6, result.indices)
        self.assertEqual(calibrate(self.scores, self.seeds, 0, self.allowed, False).cut, 100.)
        with self.assertRaises(ValueError):
            calibrate(self.scores, self.seeds, 5, self.allowed)

    def test_omit_only_usable_contributors(self):
        fit = calibrate(self.scores, self.seeds, 0, self.allowed)
        results = dict(omissions(self.scores, self.seeds, 0, self.allowed, fit))
        self.assertEqual(set(results), set(fit.indices))
        self.assertEqual(results[2].cut, 13.)
        self.assertEqual(results[3].cut, 100.)
        self.assertIsNone(results[4].cut)
        self.assertTrue(self.allowed.all())

    def test_missing_and_rejected_remain_distinct(self):
        scores = np.array([[np.nan, 3.], [2., np.nan], [3., 1.]])
        state = classify(scores, np.array([np.nan, 2., 3.]), np.array([True, False, True]))
        self.assertEqual(state.tolist(), [[1, 2], [0, 0], [4, 3]])
        with self.assertRaises(ValueError):
            classify(scores, np.array([3., np.inf, 2.]), np.ones(3, bool))

    def test_pairing_and_passage_weights(self):
        state = np.array([[4, 4, 3], [3, 1, 4], [0, 0, 0]])
        baseline = np.array([[3, 3, 4], [4, 4, 1], [0, 0, 0]])
        original = np.array([[3, 3, 3], [4, 1, 4], [0, 0, 0]])
        mask = np.full((3, 3), 15)
        changed = mask.copy()
        changed[0, 1] = 11
        group = np.array([0, 0, 1])
        out = compare(state, baseline, mask, changed, original, group)
        self.assertEqual((out['common'], out['refit_added'], out['refit_removed']), (5, 2, 1))
        self.assertEqual((out['paired'], out['gained'], out['cleared']), (3, 1, 2))
        self.assertAlmostEqual(out['balanced_coverage'], 5/12)
        self.assertAlmostEqual(out['balanced_yield'], 3/12)
        self.assertAlmostEqual(out['balanced_response'], 3/5)
        empty = compare(state*0, baseline, mask, changed, original, group)
        self.assertEqual(empty['available'], 0)
        self.assertIsNone(empty['balanced_response'])
        self.assertIsNone(empty['response'])
