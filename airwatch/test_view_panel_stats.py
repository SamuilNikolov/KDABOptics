"""Hand-scored cases for the two-view comparison, including unavailable evidence."""
import unittest

import numpy as np

from .view_panel_stats import contrast, counts, decisions, paired


class PairedWindows(unittest.TestCase):
    def setUp(self):
        # Four flights, two views, one history and three decisions. All quiet.
        self.base = np.zeros((4, 2, 1, 3, 2))
        self.mask = np.full(self.base.shape[:-1], 15, 'u1')
        self.test = self.base.copy()
        self.shifted = self.mask.copy()

    def compare(self):
        return paired(self.base, self.mask, self.test, self.shifted)

    def test_exact_threshold_and_omissions(self):
        self.test[0, 1] = [3., 4.]
        self.test[1, 0, 0, 0] = [0., -5.]
        self.test[2, :, 0, 0] = [-5., 0.]
        flags = self.compare()
        row, values = contrast(flags, ['a', 'b', 'a', 'b'])
        near, oblique = counts(flags)
        self.assertEqual((near['new'], oblique['new']), (2, 4))
        self.assertEqual((row['oblique_only'], row['near_only'], row['both_new']), (3, 1, 1))
        self.assertEqual([row[k] for k in ('improved', 'tied', 'worsened')], [1, 2, 1])
        self.assertAlmostEqual(row['difference_pp'], 16.666667)
        self.assertEqual(row['difference_pp'], row['common_difference_pp'])
        self.assertEqual((row['omit_type_low_pp'], row['omit_type_high_pp']), (-16.666667, 50.))
        self.assertEqual((row['omit_flight_low_pp'], row['omit_flight_high_pp']), (-11.111111, 33.333333))
        np.testing.assert_allclose(values, [100., -100./3, 0., 0.])

    def test_support_changes_and_earlier_warnings(self):
        self.base[0, 0, 0, :2] = [6., 0.]
        self.test[0, 0, 0, 0] = [6., 0.]
        self.test[0, 0, 0, 2] = [6., 0.]
        self.shifted[0, 0, 0, 2] = 3
        self.mask[1, 0, 0] = [1, 3, 0]
        self.shifted[1, 0, 0] = [5, 1, 0]
        self.base[self.mask < 2] = np.nan
        self.test[self.shifted < 2] = np.nan
        flags = self.compare()
        near, oblique = counts(flags)
        self.assertEqual(near['new'], 0)
        self.assertEqual(near['paired'], 8)
        self.assertEqual(near['warning'], 2)
        for k in ('different_mask', 'cleared', 'both_warn', 'neither', 'only_control', 'only_shifted'):
            self.assertEqual(near[k], 1)
        self.assertEqual((near['common'], oblique['common']), (6, 6))

    def test_restricted_subset_requires_all_four_masks(self):
        self.mask[:, 1] = self.shifted[:, 1] = 7
        self.test[:, 1] = [0., 5.]
        row, _ = contrast(self.compare(), [0, 1, 2, 3])
        self.assertEqual(row['difference_pp'], 100.)
        self.assertEqual(row['common_flights'], 0)
        self.assertIsNone(row['common_difference_pp'])

    def test_full_loss_remains_scheduled(self):
        self.mask[:] = self.shifted[:] = 0
        self.base[:] = self.test[:] = np.nan
        for row in counts(self.compare()):
            self.assertEqual((row['scheduled'], row['neither'], row['usable']), (12, 12, 0))

    def test_reject_inconsistent_support_and_dimensions(self):
        self.mask[0, 0, 0, 0] = 1
        with self.assertRaises(ValueError):
            self.compare()
        self.mask[0, 0, 0, 0] = 16
        with self.assertRaises(ValueError):
            self.compare()
        with self.assertRaises(ValueError):
            decisions(self.test[:, :1], self.shifted[:, :1])
        self.test[1, 0, 0, 0, 0] = np.nan
        with self.assertRaises(ValueError):
            decisions(self.test, self.shifted)


if __name__ == '__main__':
    unittest.main()
