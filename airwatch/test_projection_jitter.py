import csv
from itertools import product
from pathlib import Path
import unittest

import numpy as np

from .projection_jitter import ARMS, contrast, count_choices, products, score, summarize


class JitterTests(unittest.TestCase):
    def test_exact_product_with_missing_and_repeated_choices(self):
        slots = np.full((13, 2, 4), -1)
        slots[:5, 0] = [70, 99, -1, 150]
        slots[5:9, 0] = [71, 100, -1, 150]
        slots[9:, 0] = [72, 100, 130, 150]
        rows, starts, choices, common = products(slots)
        expected = list(product([70, 71, 72], [99, 100], [-1, 130], [150]))
        self.assertEqual(choices[rows == 0].tolist(), list(map(list, expected)))
        self.assertEqual(starts.tolist(), [0, 12])
        self.assertEqual(choices[-1].tolist(), [-1]*4)
        np.testing.assert_array_equal(choices[common], slots)

    def test_distinct_matching_and_cancellation(self):
        # The two common pairs cancel. Mixing frames permits both signs.
        slots = np.tile([60, 90, -1, -1], (13, 1, 1))
        slots[7:] = [61, 91, -1, -1]
        rows, starts, choices, common = products(slots)
        points = np.full((480, 2), np.nan)
        points[[60, 61, 90, 91]] = [[95, 10], [105, 10], [105, 10], [95, 10]]
        uv = np.tile([100., 10.], (len(ARMS), 1, 4, 1))
        uv[1, :, :, 0] += 5.
        valid = np.ones(uv.shape[:-1], bool)
        valid[2, 0, 0] = False
        mask, delta = score(rows, choices, points, uv, valid, 1000.)
        np.testing.assert_array_equal(mask[2], np.full(4, 2))
        np.testing.assert_array_equal(delta[0, :, 0], [0., 5., -5., 0.])
        counts = count_choices(mask, delta, starts, common)
        flags = contrast(**counts)
        self.assertEqual(counts['hits'][0, 0], 2)
        self.assertTrue(flags['possible_only_varying'][0, 0])
        self.assertEqual(counts['hits'][1, 0], 2)
        self.assertTrue(flags['common_all'][1, 0])
        self.assertTrue(flags['new_control'][1, 0])
        self.assertFalse(flags['varying_all'][1, 0])
        self.assertFalse(flags['varying_support'][2, 0])

    def test_loss_priority(self):
        mask = np.full((len(ARMS), 4), 15)
        mask[1, -1] = 1
        delta = np.zeros((*mask.shape, 2))
        delta[0, 3, 0] = 8.
        delta[1:, 0, 0] = 5.
        delta[1, 3] = np.nan
        common = np.zeros((13, 1), dtype=int)
        data = count_choices(mask, delta, np.array([0]), common)
        flags = contrast(**data)
        self.assertTrue(flags['lost_support'][1, 0])
        self.assertFalse(flags['new_control'][1, 0])
        self.assertTrue(flags['new_control'][2, 0])
        delta[0] = 0.
        quiet = count_choices(mask, delta, np.array([0]), common)
        self.assertTrue(contrast(**quiet)['quiet'][2, 0])
        delta[1:, 0] = 0.
        absent = count_choices(mask, delta, np.array([0]), common)
        rows = list(summarize('test', 'test', [1, 2, 2], [quiet, absent, absent]))
        self.assertEqual(rows[1]['lost_support'], 1)
        self.assertEqual(rows[2]['lost_equal_pct'], 50.)
        self.assertAlmostEqual(rows[2]['lost_pooled_pct'], 100/3, places=5)
        self.assertEqual(rows[2]['lost_omit_low_pct'], 0.)
        self.assertEqual(rows[2]['lost_omit_high_pct'], 100.)

    def test_refuse_invalid_data(self):
        slots = np.zeros((13, 1, 4), dtype=int)
        slots[:, 0, 1] = np.arange(13)
        with self.assertRaises(ValueError):
            products(slots)
        mask = np.zeros((len(ARMS), 1), int)
        with self.assertRaises(ValueError):
            count_choices(mask, np.zeros((*mask.shape, 2)), np.array([0]),
                          np.zeros((13, 1), int))
        wrong = np.ones_like(mask, bool)
        with self.assertRaises(ValueError):
            contrast(wrong, wrong, wrong, wrong, wrong, ~wrong, wrong)

    def test_public_nesting(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        def table(name):
            with (root/name).open(encoding='utf8', newline='') as source:
                data = list(csv.DictReader(source))
            rows = {(r['profile'], r['clock'], r['axis'], r['shift_m']): r for r in data}
            self.assertEqual(len(rows), len(data))
            return rows
        prior = table('projection_retiming.csv')
        new = table('projection_jitter.csv')
        self.assertEqual(set(prior), set(new))
        self.assertEqual(len(new), 20)
        total = 0
        for key, r in new.items():
            if r['axis'] == 'control':
                total += int(r['combinations'])
            for label, other in [('at_zero', 'at_zero'), ('common_all', 'all_offsets'),
                                 ('common_any', 'any_offset'), ('common_support', 'supported_all')]:
                self.assertEqual(r[label], prior[key][other])
            self.assertEqual(r['scheduled'], prior[key]['scheduled'])
            self.assertEqual(r['combinations'], new[(*key[:2], 'control', '0')]['combinations'])
            self.assertEqual(int(r['lost']), int(r['common_all'])-int(r['varying_all']))
            self.assertEqual(int(r['lost']), sum(int(r[s]) for s in ('lost_support', 'new_control', 'quiet')))
            self.assertEqual(int(r['possible_only_varying']), int(r['varying_any'])-int(r['common_any']))
            self.assertEqual(int(r['newly_sensitive']), int(r['possible_only_varying'])+int(r['lost']))
            self.assertLessEqual(int(r['varying_all']), int(r['varying_support']))
            self.assertLessEqual(int(r['varying_support']), int(r['common_support']))
            for label in ('varying_all', 'lost', 'newly_sensitive'):
                self.assertAlmostEqual(float(r[label+'_pooled_pct']),
                                       100*int(r[label])/int(r['scheduled']), places=5)
                self.assertLessEqual(float(r[label+'_omit_low_pct']), float(r[label+'_equal_pct']))
                self.assertLessEqual(float(r[label+'_equal_pct']), float(r[label+'_omit_high_pct']))
        self.assertEqual(total, 1340438)
