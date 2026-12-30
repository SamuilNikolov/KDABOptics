import unittest

import numpy as np

from .projection_geometry import Reference, compare, describe, strata, summary
from .test_report_projection import pinhole


class ProjectionGeometry(unittest.TestCase):
    def test_on_axis_range_and_scale(self):
        state = np.array([2500., 0., 0., 45., 0., 3.])
        lens = pinhole()
        a = describe(lens, state, 'along', 25)
        b = describe(lens, state, 'right', 25)
        self.assertAlmostEqual(a.ideal_scaled, 0.)
        self.assertAlmostEqual(a.acute_deg, 0.)
        self.assertAlmostEqual(b.ideal_scaled, 10.)
        self.assertAlmostEqual(b.ideal_px, 73.)
        self.assertAlmostEqual(b.acute_deg, 90.)
        self.assertAlmostEqual(a.px_per_m, 7300./2500.)
        np.testing.assert_array_equal(state, [2500., 0., 0., 45., 0., 3.])

    def test_outside_crop_is_still_described(self):
        state = np.array([1000., 0., 0., 45., 0., 0.])
        ref = describe(pinhole(), state, 'right', -100)
        self.assertEqual((ref.inside, ref.shifted_inside), (1, 0))
        self.assertAlmostEqual(ref.ideal_scaled, 100.)
        state[0] = 50.
        with self.assertRaises(ValueError):
            describe(pinhole(), state, 'along', -100)

    def test_midpoint_strata_include_lower_edge(self):
        ref = Reference(2000., 2000., 5., 30., 50., 5., 1, 1)
        fields = dict(strata(ref, 7, 'new', 'high-noon'))
        self.assertEqual(fields['ideal_scaled'], '[5,10)')
        self.assertEqual(fields['acute_deg'], '[30,60)')
        self.assertEqual(fields['range_m'], '[2000,3000)')
        self.assertEqual(fields['px_per_m'], '[5,10)')
        with self.assertRaises(ValueError):
            dict(strata(ref, 20, 'new', 'high-noon'))

    def test_changed_reports_are_not_new_matched_warnings(self):
        base = np.array([1., 5., 1., 4., np.nan])
        shifted = np.array([5., 2., 9., np.nan, 10.])
        before = np.array([15, 15, 15, 15, 1], 'u1')
        after = np.array([15, 15, 11, 0, 3], 'u1')
        counts = compare((base, before), (shifted, after))
        self.assertEqual((counts['paired'], counts['quiet_pairs'], counts['gained'], counts['cleared']),
                         (2, 1, 1, 1))
        self.assertEqual((counts['lost'], counts['recovered'], counts['changed']), (1, 1, 1))
        before[-1] = 15
        with self.assertRaises(ValueError):
            compare((base, before), (shifted, after))

    def test_unsupported_is_distinct_from_zero_response(self):
        self.assertIsNone(summary([])['new_per_scheduled'])
        ref = Reference(1000., 1000., 7., 8., 7., 1., 1, 1)
        empty = np.full(3, np.nan), np.zeros(3, 'u1')
        quiet = np.zeros(3), np.full(3, 15, 'u1')
        block = [(i, i, ref, compare(empty, empty)) for i in range(3)]
        data = summary(block)
        self.assertEqual((data['sparse'], data['paired_sparse'], data['new_per_scheduled']), (0, 1, 0.))
        self.assertIsNone(data['new_per_quiet_pair'])
        block.append((1, 1, ref, compare(quiet, quiet)))
        out = summary(block)
        self.assertEqual((out['paired_passages'], out['new_per_quiet_pair']), (1, 0.))
