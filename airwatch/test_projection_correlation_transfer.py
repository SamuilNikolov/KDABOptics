"""Cross-model calibration must keep held images out and distinguish control changes."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_correlation_transfer import MISSING, calibrate, summarize


class Transfer(unittest.TestCase):
    def test_isolation(self):
        m = np.full((3, 5, 5, 1, 3), 15, 'u1')
        x = np.zeros((*m.shape, 2))
        x[..., 0] = np.arange(1., 6.)[:, None, None]
        seeds = np.arange(5)
        cuts, records, c = calibrate(m, x, seeds)
        np.testing.assert_array_equal(cuts[:, -1], [4.]*3)
        self.assertTrue((c[:, :, :, -1] == 1).all())
        for held, indices, _, n, hits in records:
            self.assertNotIn(held, indices)
            self.assertEqual(n, 12)
            np.testing.assert_array_equal(hits, [3]*3)
        x[:, 1:] += 20.
        x[:, 0, -1] += 100.
        after, _, _ = calibrate(m, x, seeds)
        np.testing.assert_equal(after[:, -1], cuts[:, -1])
        m[0, 0, 0] = 3
        with self.assertRaises(ValueError):
            calibrate(m, x, seeds)

    def test_controls(self):
        s = np.arange(5)
        cuts = np.ones((3, 5))
        c = np.zeros((3, 3, 5, 5, 1, 3), 'u1')
        c[:, :, :, 3] = MISSING
        c[0, 0, 2, 0, 0, 0] = 1
        c[1, 0, 0, 0, 0, 0] = 1
        c[1, 0, 2, 0, 0, :2] = 1
        rows = list(summarize('test', c, cuts, s, s))
        r = rows[7]
        self.assertEqual(r['scheduled'], 15)
        self.assertEqual(r['complete'], 4)
        self.assertEqual(r['event'], 1)
        self.assertEqual(r['complete_event'], 0)
        self.assertEqual(r['complete_loss'], 1)
        self.assertEqual(r['gain_both'], 1)
        self.assertEqual(r['loss_eligibility'], 1)
        self.assertEqual(r['common_quiet'], 11)
        self.assertIsNone(r['diagonal_quiet'])
        self.assertEqual(rows[2]['diagonal_quiet'], 12)
        c[0, 0, 0, 3] = 0
        with self.assertRaises(ValueError):
            list(summarize('test', c, cuts, s, s))

    def test_public(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        def read(name):
            with (root/('projection_'+name+'.csv')).open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        def key(r):
            return r['profile'], r['axis'], r['shift_m']

        base = {key(r): r for r in read('axis_cutoff')
                if r['rule'] == 'norm' and r['percentile'] == '95' and r['clock'] == 'shared'}
        rows = read('correlation_transfer')
        cells = {(*key(r), r['train_rho'], r['eval_rho']): r for r in rows}
        self.assertEqual(len(cells), 90)
        self.assertEqual(len(rows), 90)
        for r in rows:
            def n(k):
                return int(r[k])
            t, e = r['train_rho'], r['eval_rho']
            reference = cells[*key(r), e, e]
            self.assertEqual(r['previous'], reference['event'])
            self.assertEqual(n('event')-n('previous'), n('gained')-n('lost'))
            self.assertEqual(n('complete_event')-int(reference['complete_event']),
                             n('complete_gain')-n('complete_loss'))
            if t == e == '0.59049':
                for x, y in (('cut_low', 'cut_min'), ('cut_high', 'cut_max'), ('raw', 'raw'),
                             ('control', 'matched_control'), ('event', 'response')):
                    self.assertEqual(r[x], base[key(r)][y])
            if n('shift_m'):
                self.assertEqual(n('gained'), n('gain_both')+n('gain_eligibility'))
                self.assertEqual(n('lost'), n('loss_both')+n('loss_eligibility'))
                self.assertEqual(r['common_quiet'], reference['common_quiet'])
                self.assertLessEqual(n('common_response'), n('event'))
                if t == e:
                    self.assertEqual(r['diagonal_quiet'], cells[*key(r), '0.0', '0.0']['diagonal_quiet'])
                    self.assertLessEqual(n('diagonal_response'), n('event'))
