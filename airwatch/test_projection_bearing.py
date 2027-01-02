import csv
from pathlib import Path
from types import SimpleNamespace
import unittest

import numpy as np

from .projection_bearing import estimate, horizontal, summarize


class BearingTests(unittest.TestCase):
    def setUp(self):
        self.b = np.tile([0., 1.], (1, 4, 1))
        self.p = np.array([[[5., 100.], [7., 102.], [9., 104.], [11., 106.]]])
        self.full = np.array([15], 'u1')

    def test_pinhole(self):
        lens = SimpleNamespace(model=1, f=500., R=np.eye(3)[[1, 0, 2]], center=np.array([50, 50]))
        x = horizontal(lens, np.array([[50., 50.], [550., 100.], [np.nan, np.nan]]))
        np.testing.assert_allclose(x[:2], [[0., 1.], [2**-.5, 2**-.5]])
        self.assertTrue(np.isnan(x[2]).all())
        with self.assertRaises(ValueError):
            horizontal(lens, np.array([[np.nan, 2.]]))

    def test_direction_and_sign(self):
        z, radial, signed = estimate(self.b, self.p, self.full)
        np.testing.assert_array_equal(z, [[5., 7., 9., 11.]])
        self.assertEqual((radial.item(), signed.item()), (6., 8.))
        reverse = self.p[:, ::-1]
        self.assertEqual(estimate(self.b, reverse, self.full)[2].item(), -8.)
        self.assertEqual(estimate(self.b, self.p*[-1, 1], self.full)[2].item(), -8.)
        self.assertEqual(estimate(self.b, self.p+[0, 500], self.full)[2].item(), 8.)
        rot = np.array([[.6, -.8], [.8, .6]])
        self.assertAlmostEqual(estimate(self.b@rot, self.p@rot, self.full)[2].item(), 8.)

    def test_first_and_last_present(self):
        self.b[0, 0] = np.nan
        self.p[0, 3] = [-10., -99.]
        z, radial, signed = estimate(self.b, self.p, np.array([6], 'u1'))
        self.assertEqual((radial.item(), signed.item()), (2., 8.))
        np.testing.assert_array_equal(z, [[np.nan, 7., 9., np.nan]])
        self.assertTrue(np.isnan(estimate(self.b, self.p, self.full)[2]).all())

    def test_course_projection_requires_unchanged_radial_sign(self):
        # Azimuth clockwise from north. Both axes can affect the same distance.
        alpha = np.radians(35.)
        for sense in (1, -1):
            forward = sense*np.array([np.sin(alpha), np.cos(alpha)])
            right = forward[::-1]*[1., -1.]
            points = np.array([4., 120.]) + np.arange(4)[None, :, None]*forward
            start = estimate(self.b, points, self.full)[2].item()
            delta = 9*forward-14*right
            end = estimate(self.b, points+delta, self.full)[2].item()
            self.assertAlmostEqual(end-start, 9*np.sin(alpha)-14*np.cos(alpha))
        # Reverse the inferred travel sense without changing any raw distance.
        changed = self.p.copy()
        changed[0, -1, 1] = 90.
        before = estimate(self.b, self.p, self.full)
        after = estimate(self.b, changed, self.full)
        np.testing.assert_array_equal(before[0], after[0])
        self.assertEqual(before[2].item(), -after[2].item())

    def test_insufficient_or_undefined(self):
        for m in (0, 4):
            self.assertTrue(np.isnan(estimate(self.b, self.p, np.array([m], 'u1'))[2]).all())
        self.p[..., 1] = 100.
        self.assertTrue(np.isnan(estimate(self.b, self.p, self.full)[2]).all())
        with self.assertRaises(ValueError):
            estimate(self.b*2., self.p, self.full)
        with self.assertRaises(ValueError):
            estimate(self.b, self.p, np.array([18], 'u1'))

    def test_weighting_and_orientation_flip(self):
        mask = np.array([15, 15, 3, 0], 'u1')[:, None, None]
        radial = np.array([10., 8., -3., np.nan])[:, None, None]
        value = np.array([26., 26., -5., np.nan])[:, None, None]
        ctrl = mask.copy()
        ctrl[0] = 7
        r = summarize('test', 'test', ('right', 25), [1, 1, 2, 3], (mask, radial, value),
                      (ctrl, abs(radial), value*0.))
        self.assertEqual((r['usable'], r['contributing'], r['correct_sign']), (3, 2, 2))
        self.assertEqual((r['paired'], r['orientation_flips']), (2, 1))
        self.assertEqual((r['equal_passage_mae_m'], r['omit_min_m'], r['omit_max_m']), (15.5, 1., 30.))
        self.assertAlmostEqual(r['mae_m'], 32/3, places=6)
        self.assertEqual(r['median_change_m'], 10.5)

    def test_public_matches_primary_support(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        def load(name):
            with (root/name).open(encoding='utf8') as f:
                rows = list(csv.DictReader(f))
            result = {(x['profile'], x['clock'], x['axis'], x['shift_m']): x for x in rows}
            self.assertEqual(len(result), len(rows))
            return result
        observed = load('projection_bearing.csv')
        original = load('report_projection.csv')
        self.assertEqual(set(observed), {k for k in original if abs(int(k[-1])) in (0, 25)})
        for k, r in observed.items():
            self.assertEqual(r['supported'], original[k]['usable'])
            self.assertEqual(r['scheduled'], original[k]['windows'])
            self.assertLessEqual(int(r['usable']), int(r['supported']))
            self.assertLessEqual(int(r['paired']), int(original[k]['matched']))
            self.assertLessEqual(int(r['orientation_flips']), int(r['paired']))
            self.assertLessEqual(float(r['median_abs_m']), float(r['p90_abs_m']))
            self.assertLessEqual(float(r['omit_min_m']), float(r['equal_passage_mae_m']))
            self.assertLessEqual(float(r['equal_passage_mae_m']), float(r['omit_max_m']))
            self.assertEqual(k[2] == 'right', bool(r['correct_sign']))
            if k[2] == 'control':
                self.assertEqual(float(r['median_change_m']), 0.)
        with (root/'projection_bearing_signs.csv').open(encoding='utf8') as f:
            signs = list(csv.DictReader(f))
        self.assertEqual(len(signs), 16)
        seen = set()
        for row in signs:
            key = row['profile'], row['clock'], 'right', row['shift_m']
            self.assertNotIn(key, seen)
            seen.add(key)
            ref = observed[key]
            self.assertEqual(row['usable'], ref['usable'])
            self.assertEqual(int(row['wrong_sign'])+int(row['zero'])+int(ref['correct_sign']),
                             int(row['usable']))
            self.assertAlmostEqual(float(row['abs_error_sum_m'])/int(row['usable']),
                                   float(ref['mae_m']), delta=5.1e-7)
            self.assertLessEqual(int(row['affected_passages']), int(row['affected_recordings']))
            self.assertLessEqual(int(row['wrong_and_flagged']), min(int(row['flagged']), int(row['wrong_sign'])))
            self.assertLessEqual(float(row['wrong_abs_error_sum_m']), float(row['abs_error_sum_m']))
            if key == ('guarded', 'shared', 'right', '-25'):
                self.assertEqual((row['affected_recordings'], row['wrong_sign']), ('1', '188'))
