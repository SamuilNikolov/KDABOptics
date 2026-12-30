"""Directional cutoff fitting, common quiet support and paired aggregate checks."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_axis_cutoff import ARMS, RULES, fit, scores, summary


class AxisCutoff(unittest.TestCase):
    def test_held_recordings_and_higher_quantile(self):
        seeds = np.array([0, 0, 1, 2, 3, 4])
        x = np.broadcast_to(np.arange(60.).reshape(6, 10), (3, 6, 10)).copy()
        x[1] *= 2.
        x[:, 2, 0] = np.nan
        cuts, records = fit(x, seeds, 95)
        self.assertEqual(records[0]['support'], 39)
        self.assertEqual(list(records[0]['index']), [2, 3, 4, 5])
        self.assertEqual(list(records[0]['warnings']), [2, 2, 2])
        np.testing.assert_array_equal(cuts[:, 0], [58., 116., 58.])
        x[:, :2] = 1000.
        changed, _ = fit(x, seeds, 95)
        np.testing.assert_array_equal(changed[:, :2], cuts[:, :2])
        self.assertTrue(np.all(changed[:, 2:] > cuts[:, 2:]))
        self.assertEqual(fit(x, seeds, 99)[0][0, 1], 59.)

    def test_support(self):
        m = np.full((len(ARMS), 5, 1), 3, 'u1')
        d = np.zeros((*m.shape, 2))
        d[0, 0] = (-3., 4.)
        np.testing.assert_array_equal(scores(d, m)[:, 0, 0, 0], [5., 3., 4.])
        m[0, 0] = 8
        with self.assertRaises(ValueError):
            scores(d, m)
        d[0, 0] = np.nan
        c = scores(d, m)[:, 0]
        with self.assertRaises(ValueError):
            fit(c, np.arange(5), 80)
        c[1, 0] = 0.
        with self.assertRaises(ValueError):
            fit(c, np.arange(5), 95)
        c[:] = np.nan
        with self.assertRaises(ValueError):
            fit(c, np.arange(5), 95)

    def test_crossed_controls_and_common_quiet(self):
        m = np.full((len(ARMS), 5, 2), 3, 'u1')
        # A matched gain from each source. A matched loss from each source.
        v = np.zeros((3, *m.shape))
        v[0, 0, 0, 0] = 5.
        v[1, 0, 0, 1] = 5.
        v[:2, 1, 0] = 5.
        v[1, 1, 1, 0] = 5.
        v[0, 1, 1, 1] = 5.
        m[1, 2] = 6
        v[1, 1, 2] = 10.
        m[2] = 0
        v[:, 2] = np.nan
        s = np.arange(5)
        cuts, records = fit(np.full((3, 5, 2), 5.), s, 95)
        out = list(summary('test', 'shared', 95, v, m, cuts, records, s, s))
        h = out[4]
        self.assertEqual((h['raw'], h['matched_raw'], h['response']), (5, 3, 2))
        self.assertEqual((h['lost'], h['gained'], h['retained']), (2, 2, 0))
        self.assertEqual((h['common_quiet'], h['common_difference_pp']), (6, 0.))
        for key in ('gain_control_only', 'loss_control_only', 'gain_common', 'loss_common'):
            self.assertEqual(h[key], 1)
        self.assertIsNone(out[7]['raw_usable_pct'])
        self.assertIsNone(out[7]['common_difference_pp'])
        self.assertEqual(out[7]['scheduled_pct'], 0.)

    def test_public_reconciliation(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'

        def key(r):
            return r['profile'], r['clock'], r['axis'], int(r['shift_m'])

        with (root/'projection_thresholds.csv').open(encoding='utf8') as f:
            earlier = {key(r): r for r in csv.DictReader(f) if r['rule'] == 'train99'}
        with (root/'projection_axis_cutoff.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        data = {(*key(r), r['percentile'], r['rule']): r for r in rows}
        self.assertEqual(len(data), len(rows))
        self.assertEqual(len(rows), 240)
        fits = {}
        for (p, t, a, m, q, rule), r in data.items():
            ref = data[p, t, a, m, q, 'norm']
            old = earlier[p, t, a, m]
            self.assertIn(rule, RULES)
            self.assertIn(q, ('95', '99'))
            self.assertIn((a, m), ARMS)
            self.assertEqual(r['scheduled'], '15840')
            self.assertEqual((r['usable'], r['matched']), (old['available'], old['paired']))
            fit_info = tuple(r[k] for k in ('cut_min', 'cut_max', 'train_min_pct', 'train_max_pct'))
            self.assertEqual(fits.setdefault((p, q, rule), fit_info), fit_info)
            if rule == 'norm' and q == '99':
                self.assertEqual((r['raw'], r['cleared']), (old['warnings'], old['cleared']))
                if m:
                    self.assertEqual(r['response'], old['gained'])
            self.assertEqual(int(r['response']), int(r['retained'])+int(r['gained']))
            self.assertEqual(int(ref['response']), int(r['retained'])+int(r['lost']))
            self.assertEqual(sum(int(r[k]) for k in ('higher', 'lower', 'tied')), 9)
            if not m:
                self.assertEqual(r['raw'], r['response'])
                self.assertFalse(r['common_quiet'])
                continue
            self.assertEqual(int(r['response']), int(r['matched_raw'])-int(r['matched_control'])+int(r['cleared']))
            for col, total in [('gain', 'gained'), ('loss', 'lost')]:
                self.assertEqual(int(r[total]), int(r[col+'_common'])+int(r[col+'_control']))
                self.assertLessEqual(int(r[col+'_control_only']), int(r[col+'_control']))
            self.assertEqual(int(r['common_response'])-int(r['common_reference']),
                             int(r['gain_common'])-int(r['loss_common']))
            self.assertEqual(int(r['common_response']), int(r['retained'])+int(r['gain_common']))
            self.assertLessEqual(int(r['common_response']), int(r['common_quiet']))
