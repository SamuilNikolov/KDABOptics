"""Verify the cumulative fit on synthetic reports with gaps and a quiet repeat."""
import unittest

import numpy as np

from .projection_vector_followup_study import paths


class Cumulative(unittest.TestCase):
    def setUp(self):
        self.b = np.tile([[.8, .6], [.8, -.6]], (1, 6, 1))
        self.keep = np.ones((1, 12), dtype=bool)
        self.h = np.tile([0., 25.], (1, 3, 1))
        self.values = np.array([0., -20., 20.])[:, None, None]*np.ones((3, 1, 12))
        self.codes = (['QWQ'], ['WWW'], ['WQW'])

    def solve(self):
        return paths(self.b, self.values, self.keep, self.codes, self.h)[0]

    def test_later_control_and_fit_do_not_change_first_estimate(self):
        self.assertEqual(self.solve(), 'BBB')
        self.values[:, 0, 4:] -= 60.
        self.assertEqual(self.solve(), 'BRR')
        # Keep the final unshifted component away from the zero-sign boundary.
        self.values[:, 0, 8:] += 192.
        self.assertEqual(self.solve(), 'BRL')
        self.codes = (['QQQ'], ['WWW'], ['WWW'])
        self.assertEqual(self.solve(), 'BRL')

    def test_single_pair_changes_estimate_after_gap(self):
        self.keep[0, 4:11] = False
        self.values[:, 0, 4:11] = np.nan
        self.codes = (['QXS'], ['WXS'], ['WXS'])
        self.values[:, 0, -1] -= 200.
        self.assertEqual(self.solve(), 'BBR')

    def test_rank_loss_or_no_warning(self):
        self.b[:, 1::2, 1] = .6
        self.assertEqual(self.solve(), 'UUU')
        self.keep[:] = False
        self.values[:] = np.nan
        self.codes = (['XXX'], ['XXX'], ['XXX'])
        self.assertEqual(self.solve(), '---')

    def test_invalid_assignment_or_shift(self):
        self.values[0, 0, 11] = np.nan
        with self.assertRaises(ValueError):
            self.solve()
        self.values[0, 0, 11] = 0.
        self.values[2, 0, 10] += 1.
        with self.assertRaises(AssertionError):
            self.solve()


if __name__ == '__main__':
    unittest.main()
