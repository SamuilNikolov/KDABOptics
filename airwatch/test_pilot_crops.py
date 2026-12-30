import csv
from pathlib import Path
import unittest

import numpy as np

from .pilot_crops import compare, CROPS, HEADS, MODELS, tops, variants


def votes(*labels):
    return np.array([np.eye(len(MODELS))[MODELS.index(k)] if k else np.full(len(MODELS), np.nan)
                     for k in labels])


class CropTests(unittest.TestCase):
    def test_components(self):
        a = np.array([3, 5, 80, 19])
        b = np.array([7, 9, 42, 13])
        m = variants(a, b)
        self.assertEqual(CROPS, ('measured', 'width', 'center', 'both'))
        np.testing.assert_array_equal(m, [[3, 5, 80], [3, 5, 42], [7, 9, 80], [7, 9, 42]])
        m[0] = 0
        self.assertEqual(a[0], 3)
        for width in [0., -1., np.nan, np.inf]:
            with self.assertRaises(ValueError):
                variants(a, (7, 9, width))

    def test_missing_is_an_outcome(self):
        a = votes('DA42', 'DA42', 'DA42', 'DA42', None, 'DA62', 'A320neo')
        b = votes('A320neo', 'B739', None, 'DA42', 'DA42', 'C172P', 'DA42')
        row = compare(a, b)
        self.assertEqual((row['n'], row['common'], row['exit_DA42'], row['enter_DA42']), (7, 5, 3, 2))
        self.assertEqual((row['exit_to_jet'], row['exit_missing']), (2, 1))
        self.assertEqual(row['median_margin_change'], 0.)
        self.assertEqual(row['DA42'], 3)
        self.assertEqual(row['missing'], 1)
        self.assertEqual(row['either_jet'], 2)

    def test_signed_score_change(self):
        a, b = votes('DA42', 'DA42'), votes('A320neo', 'B739')
        self.assertEqual(compare(a, b)['median_margin_change'], 1.5)
        self.assertEqual(compare(b, a)['median_margin_change'], -1.5)
        self.assertIsNone(compare(a, votes(None, None))['median_margin_change'])

    def test_invalid_probability_vectors(self):
        for x in [np.zeros((2, 5)), np.full((1, 5), np.inf), np.array([[np.nan, 0, 0, 1, 0]]),
                  np.array([[-1, 1, 1, 0, 0]]), np.ones((5, 1))]:
            with self.assertRaises(ValueError):
                tops(x)
        with self.assertRaises(ValueError):
            compare(votes('DA42'), votes('DA42', 'DA42'))

    def test_published_pairs(self):
        path = Path(__file__).resolve().parents[1]/'docs/metrics/pilot_crops.csv'
        with path.open(encoding='utf8') as f:
            entries = list(csv.DictReader(f))
        keys = {(p, h, k) for p in HEADS for h in HEADS[p] for k in CROPS}
        self.assertEqual(len(entries), len(keys))
        data = {(r['profile'], r['head'], r['crop']): r for r in entries}
        self.assertEqual(set(data), keys)
        for (p, h, k), row in data.items():
            a = data[p, h, 'measured']
            self.assertEqual(int(row['n']), 420)
            self.assertEqual(sum(int(row[n]) for n in (*MODELS, 'missing')), 420)
            self.assertEqual(int(row['either_jet']), int(row['A320neo'])+int(row['B739']))
            self.assertEqual(int(a['DA42'])-int(row['exit_DA42'])+int(row['enter_DA42']), int(row['DA42']))
            self.assertLessEqual(int(row['exit_missing'])+int(row['exit_to_jet']), int(row['exit_DA42']))
            self.assertLessEqual(int(row['common']), 420-max(int(row['missing']), int(a['missing'])))
            self.assertGreaterEqual(int(row['common']), 420-int(row['missing'])-int(a['missing']))
            if k == 'measured':
                self.assertEqual(int(row['exit_DA42'])+int(row['enter_DA42']), 0)
                self.assertEqual(float(row['median_margin_change']), 0.)
