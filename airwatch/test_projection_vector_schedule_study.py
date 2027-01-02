"""Synthetic schedule tests for the optional archive calculation. No recorded data are used."""
import unittest
import numpy as np

from .projection_vector_schedule_study import estimates, evaluate, windows


class Decision(unittest.TestCase):
    def setUp(self):
        self.b = np.tile([[0., 1.], [-1., 0.]], (1, 6, 1))
        self.z = np.tile([5., -4.], (1, 6))
        self.keep = np.ones_like(self.z, dtype=bool)
        self.truth = np.tile([25., 0.], (1, 3, 1))

    def test_decision_is_local(self):
        masks = np.array([[3, 2, 0], [3, 3, 3], [3, 3, 3]], dtype='u1')
        scores = np.array([[[3., 4.], [np.nan, np.nan], [np.nan, np.nan]],
                           [[3., 4.], [9., 7.], [0., 0.]],
                           [[3., 4.], [0., 0.], [500., 500.]]])
        codes = windows(masks, scores)
        self.assertEqual(codes, ['WSX', 'WWQ', 'WQW'])
        original = estimates([codes[0]], self.b, self.z, self.keep)
        self.z[:, 4:] = 1e9
        self.b[:, 4:] = np.nan
        for code in codes[1:]:
            first, value = estimates([code], self.b, self.z, self.keep)
            np.testing.assert_array_equal(first, original[0])
            np.testing.assert_array_equal(value, original[1])
        scores[0, 1] = 0.
        with self.assertRaises(ValueError):
            windows(masks, scores)

    def test_isolated_pair_and_missing_final_receipt(self):
        self.keep[:] = False
        self.keep[0, [0, 4, 5]] = True
        self.z[~self.keep] = np.nan
        self.z[0, 0] = -20.
        first, values = estimates(['SWX'], self.b, self.z, self.keep)
        self.assertEqual(first[0], 1)
        np.testing.assert_allclose(values[0], [[-7.5, -4.], [5., -4.]])
        self.assertEqual(evaluate(first, values, self.truth), ['IC'])
        self.truth[0, [0, 2]] = np.nan
        self.assertEqual(evaluate(first, values, self.truth), ['IC'])

    def test_single_pair_can_restore_rank(self):
        self.keep[0, [1, 2, 3]] = False
        self.z[~self.keep] = np.nan
        self.b[0, 4:8] = [-1., 0.]
        result = estimates(['SWQ'], self.b, self.z, self.keep)
        self.assertEqual(evaluate(*result, self.truth), ['CU'])
        self.b[0, 0] = [-1., 0.]
        result = estimates(['SWQ'], self.b, self.z, self.keep)
        self.assertEqual(evaluate(*result, self.truth), ['UU'])

    def test_no_decision_without_warning(self):
        first, values = estimates(['QQQ'], self.b, self.z, self.keep)
        self.assertTrue(np.isnan(values).all())
        self.assertEqual(evaluate(first, values, self.truth), ['--'])
        self.keep[:] = False
        self.z[:] = np.nan
        with self.assertRaises(ValueError):
            estimates(['XXW'], self.b, self.z, self.keep)
