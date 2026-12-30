"""Paired direction counts and two equivalent arithmetic decompositions."""
import unittest

import numpy as np

from .projection_mix import classify, paired, summarize
from .projection_mix_study import counts
from .projection_repeats import DRAWS, MEASURES, REPEATS
from .test_projection_wait import load
from .turn_study import pack


class Mix(unittest.TestCase):
    def test_cells(self):
        code = np.array([[[0, 2, 1, 1, 1, 1]], [[0, 1, 1, 2, 1, 2]], [[0, 2, 1, 1, 2, 2]]], 'u1')
        mask = np.where(code > 0, 7, 1).astype('u1')
        np.testing.assert_array_equal(classify(code, mask), [[1]*6])
        mask[0, 0, 2] = 15
        with self.assertRaises(ValueError):
            classify(code, mask)
        mask[:, 0, 2] = 1
        with self.assertRaises(ValueError):
            classify(code, mask)

    def test_hand_calculation(self):
        # The second passage has twice the exposure and warns only to the right.
        joint = np.array([[[1, 1, 0, 1, 0, 1]], [[0, 0, 0, 0, 8, 0]]])
        r = paired(joint)
        self.assertAlmostEqual(r['pooled_difference'][0], 700/12)
        self.assertAlmostEqual(r['equal_difference'][0], 37.5)
        self.assertAlmostEqual(r['pooled_conditional'][0], 70.)
        self.assertAlmostEqual(r['equal_conditional'][0], 50.)
        self.assertAlmostEqual(r['weight_quiet'][0], 5.)
        self.assertAlmostEqual(r['weight_control'][0], 2.5)
        self.assertAlmostEqual(r['weight_usable'][0], 2.5)
        self.assertAlmostEqual(r['weight_conditional'][0], 100*(7/12-.375)-5.)
        self.assertEqual([r[k][0] for k in ('no_quiet', 'zero', 'negative', 'positive')], [0, 0, 1, 1])
        self.assertEqual(paired(joint[::-1])['weight_total'][0], r['weight_total'][0])

    def test_empty_passage_and_tie(self):
        joint = np.array([[[6, 0, 0, 0, 0, 0]], [[0, 4, 0, 0, 0, 0]], [[0, 0, 2, 1, 1, 2]]])
        r = paired(joint)
        self.assertEqual([r[k][0] for k in ('no_quiet', 'zero', 'negative', 'positive')], [2, 1, 0, 0])
        self.assertAlmostEqual(r['pooled_quiet'][0], 37.5)
        self.assertAlmostEqual(r['equal_quiet'][0], 100/3)
        with self.assertRaises(ValueError):
            paired(joint[:2])
        with self.assertRaises(ValueError):
            paired(joint.astype(float))

    def test_omit_before_average(self):
        joint = np.zeros((9, REPEATS+1, 6), int)
        joint[:, :, 2] = 6*3*DRAWS
        joint[-1, :, 2] += 3*DRAWS
        joint[0, 1::2, [2, 4]] = np.array([[0], [6*3*DRAWS]])
        joint[1, 2::2, [2, 4]] = np.array([[0], [6*3*DRAWS]])
        rows = {r['measure']: r for r in summarize('shared', joint)}
        self.assertEqual(rows['equal_difference_omit_min']['average'], 0.)
        self.assertEqual(rows['equal_difference_omit_max']['average'], 12.5)
        self.assertEqual(rows['equal_difference_omit_max']['original'], 0.)
        with self.assertRaises(ValueError):
            list(summarize('shared', joint[:8]))

    def test_public_identities(self):
        rows = load('mix')
        data = {(r['clock'], r['measure']): r for r in rows}
        self.assertEqual(len(data), 82)
        self.assertEqual(len(rows), len(data))
        prior = {(r['clock'], r['endpoint'], r['axis'], r['scale']): r for r in load('repeats')}
        for c in ('shared', 'late100'):
            for field in ('original', 'average', 'sd', 'low', 'high', 'mcse'):
                def value(key):
                    return float(data[c, key][field])
                for axis, key in [('control', 'control'), ('along', 'along'), ('right', 'right'),
                                  ('right_minus_along', 'difference')]:
                    for scale in ('pooled', 'equal'):
                        r = prior[c, 'window_event', axis, scale+'_pp']
                        self.assertEqual(value(scale+'_'+key), float(r[field]))
                for key in ('along_only', 'neither'):
                    self.assertEqual(value('count_'+key), 0.)
                if field in ('original', 'average'):
                    self.assertEqual(value('positive'), 9.)
                    self.assertEqual(sum(value('count_'+name) for name in
                                         ['unavailable', 'control_warning', 'neither', 'along_only',
                                          'right_only', 'both']), 15840.)
                    self.assertAlmostEqual(value('weight_total'), value('pooled_difference')-value('equal_difference'))
                    self.assertAlmostEqual(value('weight_total'), value('weight_quiet')+value('weight_conditional'))
                    self.assertAlmostEqual(value('weight_quiet'), value('weight_usable')+value('weight_control'))
                if field == 'original':
                    for scale in ('pooled', 'equal'):
                        self.assertAlmostEqual(value(scale+'_difference'),
                                               value(scale+'_conditional')*value(scale+'_quiet')/100)

    def test_frozen_parent(self):
        code = np.ones((3, REPEATS+1, DRAWS*3), 'u1')
        mask = 15*code
        prior = np.zeros((len(MEASURES), 3, REPEATS+1), int)
        prior[0] = DRAWS*3
        self.assertTrue((counts(pack(mask, 'u1'), pack(code, 'u1'), pack(prior, '<i2'))[:, 2] == DRAWS*3).all())
        prior[1, 1, 2] = 3
        with self.assertRaises(AssertionError):
            counts(pack(mask, 'u1'), pack(code, 'u1'), pack(prior, '<i2'))
