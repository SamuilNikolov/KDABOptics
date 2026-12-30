import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_midpoint import EPS, SIGNS, sign, split, summarize


class MidpointTest(unittest.TestCase):
    def test_constant_point_and_zero_denominator(self):
        points = np.zeros((2, 3, 3, 2))
        points[1, 1, :, :] = 3.
        np.testing.assert_array_equal(split(points), 0.)

    def test_reverse_and_scale(self):
        points = np.array([[-1., 0.], [1., 0.], [0., 0.]])
        ref = np.array([[.25, 0.], [.25, 0.], [-.75, 0.]])
        errors = ref[None, :, None]-points
        expected = np.array([[[.5, .5, 0.], [.5, .5, 0.], [-1.5, .5, -2.]]])
        np.testing.assert_allclose(split(errors), expected)
        np.testing.assert_allclose(split(2*errors[:, :, [1, 0, 2]]), -2*expected)
        errors[0, 1, 1, 1] = .1
        with self.assertRaises(ValueError):
            split(errors)
        np.testing.assert_array_equal(sign(EPS*np.arange(-2, 3)), [0, 1, 1, 1, 2])

    def test_unequal_reuse(self):
        keys = np.array([[1, 1, 60, 61], [1, 1, 60, 61], [1, 1, 62, 63], [2, 2, 60, 61]])
        data = np.zeros((4, 3, 3))
        data[:, 0, 0] = [5., 5., -2., -2.]
        data[:, 0, 1] = data[:, 0, 0]
        rows = [r for r in summarize(keys, data) if r['epoch'] == 'query']
        np.testing.assert_allclose([r['difference'] for r in rows], [1.5, 1/3, -.25])
        self.assertEqual((rows[0]['pairs'], rows[0]['maximum'], rows[0]['reused']), (3, 2, 1))
        self.assertEqual(rows[2]['tie_to_tie'], 4)
        self.assertEqual((rows[2]['difference_low'], rows[2]['difference_high']), (-2., 1.5))
        with self.assertRaises(ValueError):
            list(summarize(keys[:-1], data[:-1]))

    def test_aggregates(self):
        def read(name):
            path = Path(__file__).resolve().parents[1]/f'docs/metrics/projection_{name}.csv'
            with path.open() as src:
                return list(csv.DictReader(src))
        prior = {('query' if r['epoch'] == 'query' else r['clock']): r
                 for r in read('interpolate_error') if r['rule'] == 'later' and r['subset'] == 'midpoint'}
        rows = read('midpoint')
        self.assertEqual(len(rows), 9)
        self.assertEqual(len({(r['weight'], r['epoch']) for r in rows}), 9)
        for row in rows:
            ref = prior[row['epoch']]
            self.assertEqual(row['slots'], ref['n'])
            self.assertEqual(row['earlier'], ref['worse'])
            self.assertEqual(row['later'], ref['improved'])
            self.assertEqual(row['tie'], ref['tied'])
            self.assertEqual(int(row['once'])+int(row['reused']), int(row['pairs']))
            self.assertEqual(sum(int(row['passage_'+s]) for s in SIGNS), int(row['passages']))
            self.assertAlmostEqual(float(row['difference']), float(row['optical'])+float(row['motion']))
            if row['weight'] == 'request':
                self.assertAlmostEqual(float(row['difference']), -float(ref['change']))
            for name in ('difference', 'optical', 'motion'):
                self.assertLessEqual(float(row[name+'_low']), float(row[name])+1.e-10)
                self.assertGreaterEqual(float(row[name+'_high']), float(row[name])-1.e-10)
            for k, s in zip(('worse', 'tied', 'improved'), SIGNS, strict=True):
                self.assertEqual(sum(int(row[s+'_to_'+y]) for y in SIGNS), int(prior['shared'][k]))
                self.assertEqual(sum(int(row[y+'_to_'+s]) for y in SIGNS), int(prior['late100'][k]))
