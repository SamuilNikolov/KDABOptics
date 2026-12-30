"""Paired delays preserve the optical observations. The counterfactual holds height fixed."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_age_equivalence import paired_vectors, summarize, treatments
from .test_projection_wait import load


def load_original():
    with (Path(__file__).resolve().parents[1]/'docs/metrics/report_projection.csv').open() as f:
        return list(csv.DictReader(f))


class AgeEquivalence(unittest.TestCase):
    def test_constant_horizontal_motion(self):
        now = np.array([[10., 20., 30.], [50., 20., 10.]])
        old = np.array([[7., 16., 30.], [50., 27., 12.]])
        streams, offsets = treatments(now, old, np.array([[30., 40.], [0., -70.]]))
        np.testing.assert_equal(streams[0], now)
        np.testing.assert_equal(streams[3], old)
        np.testing.assert_equal(streams[1], streams[2])
        np.testing.assert_equal(streams[1, 0], old[0])
        np.testing.assert_equal(streams[1, 1], [50., 27., 10.])
        np.testing.assert_equal(offsets, [5., 7.])
        with self.assertRaises(ValueError):
            treatments(now, old, np.full((2, 2), np.nan))

    def test_mask_and_threshold(self):
        masks = np.array([[[3, 7, 1]]]*4, 'u1')
        masks[1, 0, 1] = 11
        x = np.zeros((*masks.shape, 2))
        x[..., 2, :] = np.nan
        x[:, 0, 0] = [(0., 0.), (3., 4.), (3., 3.), (0., 4.)]
        calls, usable, dif = paired_vectors(x, masks)
        np.testing.assert_equal(usable, [[True, False, False]])
        np.testing.assert_equal(calls[:, 0, 0], [1, 2, 1, 1])
        np.testing.assert_equal(calls[:, 0, 2], 0)
        np.testing.assert_equal(dif[:, 0, 0], [[-3., 0.], [0., -1.], [-3., 1.]])
        self.assertTrue(np.isnan(dif[:, ~usable]).all())
        masks[0, 0, 2] = 3
        with self.assertRaises(ValueError):
            paired_vectors(x, masks)

    def test_pairs_with_equal_totals(self):
        masks = np.full((4, 1, 3), 15, 'u1')
        x = np.zeros((*masks.shape, 2))
        x[1, 0, 0, 0] = x[3, 0, 1, 0] = 5.
        codes, ok, dif = paired_vectors(x, masks)
        data = [np.stack((y, y)) for y in (masks, codes, ok, dif)]
        r = summarize('test', *data, np.full((2, 1, 12), 3.), np.arange(2), np.arange(2))
        self.assertEqual((r['rearward_new'], r['older_new'], r['shared_new'], r['changed']), (2, 2, 0, 4))
        self.assertEqual(r['contributing_pairs'], 24)
        self.assertEqual(r['new_equal_pp'], 0.)
        data[2][0, 0, 2] = False
        with self.assertRaises(ValueError):
            summarize('test', *data, np.full((2, 1, 12), 3.), np.arange(2), np.arange(2))

    def test_public(self):
        data = load('age_equivalence')
        self.assertEqual(len(data), 2)
        for row in data:
            def n(k):
                return int(row[k])
            for name, field in (('shared', 'original'), ('late100', 'older')):
                prior, = [v for v in load_original() if v['profile'] == row['profile']
                          and v['clock'] == name and v['axis'] == 'control']
                self.assertEqual(n('matched'), int(prior['usable']))
                self.assertEqual(n(field), int(prior['warnings']))
            self.assertEqual(n('different_mask'), 0)
            self.assertEqual(n('original_missing')+n('matched'), n('scheduled'))
            self.assertEqual(n('both')+n('changed'), n('either'))
            self.assertEqual(n('either')+n('neither'), n('matched'))
            self.assertEqual(n('rearward_only')+n('older_only'), n('changed'))
            self.assertEqual(n('shared_new')+n('either_new'), n('older_new')+n('rearward_new'))
            for field in ('rearward', 'older'):
                self.assertEqual(n('original')+n(field+'_new')-n(field+'_cleared'), n(field))
            self.assertEqual(n('horizontal_flip'), 0)
            self.assertEqual(n('height_flip'), n('changed'))
            expected = (11102, 773, 768, 40) if row['profile'] == 'guarded' else (11195, 1769, 1766, 31)
            self.assertEqual((n('matched'), n('either'), n('both'), n('shared_new')), expected)
