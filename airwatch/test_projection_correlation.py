"""Verify coupled draws, exact matched membership and public control reproduction."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .pixel_clock import noise
from .projection_correlation import LEVELS, compare, histories, recur


class Correlation(unittest.TestCase):
    def test_innovations(self):
        old = noise(3).noise
        draws, models = histories(3, old)
        np.testing.assert_array_equal(models[0], old[..., :3])
        np.testing.assert_array_equal(models[1], draws)
        for x in models:
            np.testing.assert_array_equal(x[:, 0], old[:, 0, :3])
        with self.assertRaises(AssertionError):
            histories(5, old)

    def test_stationary(self):
        basis = np.broadcast_to(np.eye(12)[..., None], (12, 12, 3))
        indices = np.arange(12)
        for rho in LEVELS:
            transform = recur(basis, rho)[:, :, 0]
            cov = transform.T @ transform
            expected = rho**np.abs(indices[:, None]-indices[None, :])
            np.testing.assert_allclose(cov, expected, rtol=0., atol=1e-14)
            self.assertAlmostEqual(cov[0, 3], rho**3)
        with self.assertRaises(ValueError):
            recur(basis, 1.)

    def test_transitions(self):
        mask = np.full((3, 2, 2, 1, 3), 3, 'u1')
        warn = np.zeros_like(mask, bool)
        groups = np.arange(2)
        warn[0, 1, 0] = True
        warn[1, 1, 0, 0, 0] = True
        warn[1, 0, 0, 0, 0] = True
        warn[1, 1, 1, 0, 0] = True
        mask[1, :, 0, 0, 2] = 5
        mask[1, 1, 1, 0, 1] = 0
        mask[2, :, 1, 0, 2] = 0
        row = compare(mask, warn, True, groups, groups)[1]
        self.assertEqual(row['matched'], 5)
        self.assertEqual(row['common'], 4)
        self.assertEqual(row['gained'], 1)
        self.assertEqual(row['lost'], 2)
        self.assertEqual(row['quiet_lost'], 1)
        self.assertEqual(row['quiet_gained'], 1)
        self.assertEqual(row['different_mask'], 1)
        self.assertEqual(row['lost_support'], 1)
        self.assertEqual(row['both_quiet'], 3)
        self.assertEqual(row['all_quiet'], 2)
        self.assertEqual(row['partial'], 1)
        self.assertEqual(row['same_complete'], 0)
        self.assertEqual(row['pooled_pp'], -16.666667)
        with self.assertRaises(ValueError):
            compare(mask, warn, False, groups, groups)
        warn[1, 1, 1, 0, 1] = True
        with self.assertRaises(ValueError):
            compare(mask, warn, True, groups, groups)

    def test_public(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        def read(name):
            with (root/(name+'.csv')).open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        def key(r):
            return r['profile'], r['clock'], r['axis'], r['shift_m']

        windows = {key(r): r for r in read('report_projection')}
        encounters = {key(r): r for r in read('projection_encounter')}
        rows = read('projection_correlation')
        self.assertEqual(len({(*key(r), r['rho']) for r in rows}), 120)
        self.assertEqual(len(rows), 120)
        for r in rows:
            def n(k):
                return int(r[k])
            self.assertEqual(n('histories'), n('no_windows')+n('partial')+n('complete'))
            self.assertEqual(n('common_current')-n('common_original'), n('gained')-n('lost'))
            self.assertEqual(n('quiet_current')-n('quiet_original'), n('quiet_gained')-n('quiet_lost'))
            self.assertEqual(n('matched'), n('common')+n('different_mask')+n('gained_support'))
            self.assertLessEqual(n('all_quiet'), n('both_quiet'))
            self.assertLessEqual(n('all_quiet_response'), n('quiet_current'))
            if float(r['rho']) != LEVELS[0]:
                continue
            self.assertEqual(n('gained')+n('lost'), 0)
            for x, y in (('usable', 'usable'), ('warnings', 'warnings'), ('matched', 'matched'),
                         ('new', 'gained_alerts'), ('cleared', 'lost_alerts')):
                self.assertEqual(r[x], windows[key(r)][y])
            for x, y in (('complete', 'complete'), ('complete_warned', 'complete_warning'),
                         ('partial', 'incomplete'), ('no_windows', 'unobserved')):
                self.assertEqual(r[x], encounters[key(r)][y])
