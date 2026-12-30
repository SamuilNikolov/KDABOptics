"""Tests for first confirmation and paired credit using the public onset summaries."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_confirm import ARMS, LAGS, decisions
from .projection_confirm_figure import series


def panel():
    a = np.zeros((2, 1, 9))
    return a, np.full(a.shape, 15, 'u1')


class Confirmation(unittest.TestCase):
    def test_overlap_and_first_possible_time(self):
        x, m = panel()
        x[1, 0, 1:] = 5.
        for lag, shared in [(0, -1), (1, 3), (4, 0)]:
            r = decisions(x, m, lag)
            self.assertEqual(r['first'][1, 0], lag+1)
            self.assertEqual(r['last'][1, 0], 8)
            self.assertEqual(r['status'][1, 0], 6)
            self.assertEqual(r['shared'][1, 0], shared)
            self.assertEqual(r['opportunities'][1, 0], 256-2**lag)
        # Compare absolute packet indices across the shifted windows.
        m[:, 0, 1:3] = [9, 12]
        self.assertEqual(decisions(x, m, 1)['shared'][1, 0], 1)

    def test_interruption_and_missing_opening(self):
        x, m = panel()
        x[1, 0, 1:] = 6.
        x[:, :, 2] = np.nan
        m[:, :, 2] = 7
        r = decisions(x, m, 1)
        self.assertEqual(r['first'][1, 0], 4)
        self.assertEqual(r['opportunities'][1, 0], 248)
        self.assertEqual(decisions(x, m, 4)['first'][1, 0], 5)
        x[:, :, 0] = np.nan
        m[:, :, 0] = 1
        self.assertEqual(decisions(x, m, 1)['status'][1, 0], 0)
        x[:, :, 0] = 5.
        m[:, :, 0] = 3
        self.assertEqual(decisions(x, m, 1)['status'][1, 0], 1)

    def test_first_constituent_and_control(self):
        x, m = panel()
        x[0, 0, 1] = 7.
        x[1, 0, 1:] = 6.
        self.assertEqual(decisions(x, m, 0)['status'][1, 0], 4)
        self.assertEqual(decisions(x, m, 1)['status'][1, 0], 6)
        m[0, 0, 1] = 13
        for lag in (1, 4):
            r = decisions(x, m, lag)
            self.assertEqual(r['status'][1, 0], 5)
            self.assertEqual(r['first'][1, 0], 1+lag)
        x[0, 0, 2] = 5.
        self.assertEqual(decisions(x, m, 1)['status'][1, 0], 4)

    def test_integrity(self):
        x, m = panel()
        with self.assertRaises(ValueError):
            decisions(x, m, 3)
        m[1, 0, 0] = 14
        with self.assertRaises(ValueError):
            decisions(x, m, 1)
        m[1, 0, 0] = 15
        m[0, 0, 1] = 3
        with self.assertRaises(ValueError):
            decisions(x, m, 1)

    def test_public_evidence(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'

        def key(r):
            return r['profile'], r['clock'], r['shape'], r['axis'], int(r['shift_m'])

        with (root/'projection_onset.csv').open(encoding='utf8') as f:
            earlier = {key(r): r for r in csv.DictReader(f) if r['rule'] == 'fixed' and key(r)[2:] in ARMS}
        with (root/'projection_confirm.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        data = {(key(r), int(r['lag_s']), int(r['horizon_s'])): r for r in rows}
        self.assertEqual(len(data), 432)
        self.assertEqual(len(rows), len(data))
        self.assertEqual(len(earlier), 72)
        for k, old in earlier.items():
            for lag in LAGS:
                for horizon in (4, 8):
                    r = data[k, lag, horizon]
                    label = 'incremental' if k[-1] else 'warned'
                    self.assertEqual(r['single'], old[f'{label}_{horizon}s'])
                    self.assertEqual(r['quiet'], old['quiet'])
                    self.assertEqual(r['scheduled'], old['scheduled'])
                    self.assertEqual(int(r['quiet']), int(r['opportunities'])+int(r['unavailable']))
                    self.assertLessEqual(int(r['raw']), int(r['opportunities']))
                    self.assertEqual(r['response'], r[f'by_{horizon}s'])
                    self.assertEqual(int(r['raw']), sum(int(r[f]) for f in
                                     ('response', 'prior_control', 'changed_mask')))
                    self.assertEqual(int(r['both']), sum(int(r[f'delay_{s}s']) for s in range(lag, 8)))
                    self.assertEqual(int(r['response']), int(r['both'])+int(r['gained']))
                    self.assertEqual(int(r['single']), int(r['both'])+int(r['lost']))
                    if lag:
                        self.assertEqual(int(r['raw']), sum(int(r[f'shared_{s}']) for s in range(4)))
                    else:
                        self.assertEqual(r['single'], r['response'])
                    if lag == 4:
                        self.assertEqual(r['shared_0'], r['raw'])
                        self.assertEqual(r['by_4s'], '0')
                    if horizon == 4:
                        self.assertEqual(data[k, lag, 8]['by_4s'], r['response'])
        chart = series()
        self.assertAlmostEqual(chart['control', 1][-1], 21400./3523)
        self.assertAlmostEqual(chart['along', 1][-1], 41000./3523)
        self.assertAlmostEqual(chart['right', 1][-1], 339900./3523)
