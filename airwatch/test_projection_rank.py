"""Within-recording ordering and coverage on matched schedules."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_rank import ARMS, PEERS, RULES, grouped, rank


class Rank(unittest.TestCase):
    def test_allowed_indices(self):
        self.assertTrue(np.all(PEERS.sum(axis=1) == 75))
        np.testing.assert_array_equal(PEERS, PEERS.T)
        self.assertFalse(PEERS[0, 0])
        self.assertFalse(PEERS[0, 1])
        self.assertFalse(PEERS[0, 16])
        self.assertTrue(PEERS[0, 17])

    def test_masks_credit_and_ties(self):
        m = np.zeros((len(ARMS), 96, 3), 'u1')
        m[:, [0, 17], 0] = 3
        m[:, 34, 0] = 6
        m[2, 17, 0] = 9
        x = np.where(m[..., None] > 0, np.zeros((*m.shape, 2)), np.nan)
        x[1, 0, 0, 1] = -1.
        r = rank(x, m)
        self.assertEqual(r['matched'][0].sum(), 3)
        self.assertEqual(r['peers'][0].sum(), 2)
        self.assertEqual(r['peers'][0, 34, 0], 0)
        self.assertEqual(r['peers'][2].sum(), 0)
        self.assertEqual(r['ties'][0, 0].sum(), 2)
        self.assertEqual(r['wins'][0, 1].sum(), 1)
        self.assertEqual(r['ties'][1, 1].sum(), 2)
        self.assertEqual(r['loss2'][1, 1].sum(), 1)
        m[0, 0, 0] = 0
        with self.assertRaises(ValueError):
            rank(x, m)

    def test_unsupported_groups(self):
        n = np.array([4, 0, 0])
        r = grouped(n, n, n, np.arange(3), np.arange(3))
        self.assertEqual(r['equal'], .5)
        self.assertEqual(r['supported'], 1)
        self.assertIsNone(r['omit_seed_low_pp'])
        self.assertIsNone(grouped(n*0, n*0, n*0, np.arange(3), np.arange(3))['equal'])

    def test_public_reconciliation(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'

        def key(r):
            return r['profile'], r['clock'], r['point'], r['axis'], r['shift_m'], r['rule']

        with (root/'projection_axes.csv').open(encoding='utf8') as f:
            earlier = {key(r): r for r in csv.DictReader(f) if r['point'] != 'report'}
        with (root/'projection_rank.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        data = {key(r): r for r in rows}
        self.assertEqual(len(data), len(rows))
        self.assertEqual(len(rows), 240)
        self.assertEqual(set(data), set(earlier))
        for k, r in data.items():
            n = int(r['pairs'])
            self.assertEqual(r['matched'], earlier[k]['matched'])
            self.assertEqual(int(r['matched']), int(r['no_peer'])+int(r['comparable']))
            self.assertEqual(n, sum(int(r[f]) for f in ('wins', 'ties', 'losses')))
            self.assertEqual(n % 2, 0)
            self.assertLessEqual(n, 75*int(r['comparable']))
            self.assertEqual(r['pairs'], data[(*k[:-1], RULES[0])]['pairs'])
            self.assertAlmostEqual(float(r['pooled']), (int(r['wins'])+.5*int(r['ties']))/n, places=7)
            self.assertAlmostEqual(float(r['difference_pp']),
                                   50.*(int(r['gain2'])-int(r['loss2']))/n, places=7)
            if k[4] == '0':
                self.assertEqual(float(r['pooled']), .5)
                self.assertEqual(float(r['equal']), .5)
