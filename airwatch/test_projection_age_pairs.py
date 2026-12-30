import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .projection_age_pairs import ARMS, MISSING, compare, summarize
from .projection_age_figure import SOURCE, series


class AgePairTests(unittest.TestCase):
    def setUp(self):
        self.mask = np.full((2, len(ARMS), 8), 15)
        self.delta = np.zeros((*self.mask.shape, 2))
        self.start = np.arange(0, 8, 2)
        self.common = np.tile(self.start, (13, 1))
        self.common[-1] += 1

    def record(self):
        return compare(self.mask, self.delta, self.start, self.common)

    def test_paired_extrema(self):
        # In the first two windows, opposite gains cancel at both common choices.
        self.delta[0, 1, [0, 3, 4, 5], 0] = 5.
        self.delta[1, 1, [1, 2, 6, 7], 0] = 5.
        row = list(summarize('test', [1], [self.record()]))[1]
        self.assertEqual((row['gain_all'], row['loss_all'], row['both_signs']), (1, 1, 2))
        self.assertEqual((row['gain_any'], row['loss_any']), (3, 3))
        self.assertEqual((row['common_min'], row['common_max']), (0, 0))
        self.assertEqual((row['varying_min'], row['varying_max']), (-2, 2))
        self.assertEqual((row['low_equal_pp'], row['high_equal_pp']), (-50., 50.))
        self.assertIsNone(row['low_omit_min_pp'])

    def test_membership_and_missing(self):
        self.mask[0, 0, 0] = 1
        self.delta[0, 0, 0] = np.nan
        self.mask[1, 1, 3] = 3
        self.mask[:, :, 5] = 7
        self.delta[0, 1, :, 0] = 5.
        r = self.record()
        self.assertEqual(r['losses'][1].tolist(), [MISSING, MISSING, 2, 2])
        row = list(summarize('test', [1], [r]))[1]
        self.assertEqual((row['eligible'], row['changed_mask'], row['no_support']), (2, 1, 1))
        self.assertEqual((row['net'], row['low_pooled_pp']), (-2, -100.))
        self.mask.fill(0)
        self.delta.fill(np.nan)
        row = next(summarize('test', [1], [self.record()]))
        self.assertEqual(row['eligible'], 0)
        self.assertIsNone(row['net'])
        self.assertIsNone(row['low_equal_pp'])

    def test_new_warning_needs_quiet_control(self):
        self.delta[:, 1, :, 0] = 6.
        self.delta[1, 0, :, 0] = 5.
        changed = self.record()
        self.delta[1, 0] = 0.
        steady = self.record()
        control, along, *_ = summarize('test', [1, 2, 2], [changed, steady, steady])
        self.assertEqual(control['gained'], 4)
        self.assertEqual(along['lost'], 4)
        self.assertEqual(along['low_equal_pp'], -50.)
        self.assertAlmostEqual(along['high_pooled_pp'], -100/3, places=5)
        self.assertEqual((along['low_omit_min_pp'], along['low_omit_max_pp']), (-100., 0.))

    def test_reject_cross_window_choice(self):
        self.common[1, 0] = 3
        with self.assertRaises(ValueError):
            self.record()

    def test_public_age_bounds(self):
        points, denominators = series()
        self.assertEqual(len(points), 10)
        self.assertEqual(denominators, {'guarded': 11092, 'bundled': 11178})
        with SOURCE.with_name('projection_jitter.csv').open(encoding='utf8') as f:
            baseline = {(r['profile'], r['axis'], r['shift_m'], r['clock']): r for r in csv.DictReader(f)}
        with SOURCE.open(encoding='utf8') as f:
            for r in csv.DictReader(f):
                key = r['profile'], r['axis'], r['shift_m']
                self.assertEqual(int(r['contributing']), 9)
                for clock, field in [('shared', 'original'), ('late100', 'older')]:
                    previous = baseline[(*key, clock)]
                    self.assertLessEqual(int(r['eligible']), int(previous['varying_support']))
                    self.assertLessEqual(int(r[field]), int(previous['at_zero']))
                    self.assertLessEqual(int(previous['at_zero'])-int(r[field]),
                                         int(previous['scheduled'])-int(r['eligible']))
                for side in ('low', 'high'):
                    self.assertLessEqual(float(r[side+'_omit_min_pp']), float(r[side+'_equal_pp']))
                    self.assertLessEqual(float(r[side+'_equal_pp']), float(r[side+'_omit_max_pp']))
                if key[1] == 'along':
                    if int(key[2]) > 0:
                        self.assertLess(float(r['high_omit_max_pp']), 0.)
                    else:
                        self.assertGreater(float(r['low_omit_min_pp']), 0.)

    def test_reject_damaged_figure_input(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'cases.csv'
            lines = SOURCE.read_text(encoding='utf8').splitlines()
            for body in (lines[:-1], lines+[lines[-1]], [s.replace(',11092,', ',11093,') for s in lines]):
                path.write_text('\n'.join(body), encoding='utf8')
                with self.assertRaises(ValueError):
                    series(path)
