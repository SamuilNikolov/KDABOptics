import csv
import unittest

import numpy as np

from .projection_clock_audit import METRICS, components, holdout, same, summarize


class TransferredClockTests(unittest.TestCase):
    def test_equal_weight_by_aircraft_and_missing_choices(self):
        labels = {i: i//2 for i in range(10)}
        ticks = {i: np.full(3, x) for i, x in enumerate(
            [15., 15., 1., 2., 4., 5., 6., np.nan, 9., 10.])}
        ticks[8][1:] = ticks[9][1:] = ticks[6][2] = np.nan
        ids, groups, center = holdout(labels, 0, ticks)
        self.assertEqual(ids, [[2, 3], [4, 5], [6, 7], [8, 9]])
        same(groups[:, 0], np.array([1.5, 4.5, 6., 9.5]))
        same(center, np.array([5.25, 4.5, np.nan]))
        ticks[0][:] = ticks[1][:] = -10.
        same(holdout(labels, 0, ticks)[2], center)
        labels[1] = 2
        with self.assertRaises(ValueError):
            holdout(labels, 0, ticks)

    def test_image_later_than_measurement(self):
        # A 450 ms estimate requests 2.55 s. Jitter places the report at 2.51 s.
        item = components(.45, .01, 76/30, 3.)
        self.assertAlmostEqual(item['exposure_minus_epoch'], 76/30-2.51)
        self.assertAlmostEqual(item['exposure_minus_older_epoch'], 76/30-2.41)
        self.assertAlmostEqual(item['exposure_minus_requested'], -1/60)
        self.assertAlmostEqual(item['negative_epoch_jitter'], -.01)
        self.assertAlmostEqual(item['nominal_minus_estimated'], .05)

    def test_missing_and_inclusive(self):
        row = summarize('test', [np.nan, 25., -25., 100., -101.])
        self.assertEqual((row['measured'], row['missing']), (4, 1))
        self.assertEqual((row['within_25ms'], row['within_100ms']), (2, 3))
        self.assertEqual((row['mean_ms'], row['mae_ms']), (-.25, 62.75))
        self.assertIsNone(summarize('empty', [np.nan])['abs_p95_ms'])
        with self.assertRaises(ValueError):
            summarize('invalid', [np.inf])
        with self.assertRaises(ValueError):
            same(np.array([.5]), np.array([.6]))

    def test_public_accounting(self):
        with METRICS.open(encoding='utf8') as f:
            data = {x['scope']: x for x in csv.DictReader(f)}
        with (METRICS.parent/'projection_frame_tie.csv').open(encoding='utf8') as f:
            frame, = [x for x in csv.DictReader(f) if x['clock'] == 'shared' and x['axis'] == 'control']
        self.assertEqual(len(data), 8)
        for key, n in [('target_exclusion', 5), ('passage_history', 9), ('recording_replay', 55)]:
            r = data.pop(key)
            self.assertEqual((int(r['scheduled']), int(r['measured']), int(r['missing'])), (96*n, 96*n, 0))
        for r in data.values():
            self.assertEqual((r['scheduled'], r['measured'], r['missing']),
                             (frame['matched_slots'], frame['matched_slots'], '0'))
            self.assertLessEqual(int(r['within_25ms']), int(r['within_100ms']))
            self.assertLessEqual(int(r['within_100ms']), int(r['measured']))
            self.assertLessEqual(abs(float(r['mean_ms'])), float(r['mae_ms']))
            self.assertLessEqual(float(r['mae_ms']), float(r['rms_ms']))
        nominal = data.pop('exposure_minus_epoch')
        older = data.pop('exposure_minus_older_epoch')
        avg = float(nominal['mean_ms'])
        self.assertAlmostEqual(sum(float(r['mean_ms']) for r in data.values()), avg, delta=2.e-6)
        self.assertAlmostEqual(float(older['mean_ms'])-avg, 100.)
        self.assertAlmostEqual(float(older['rms_ms'])**2-float(nominal['rms_ms'])**2,
                               10000+200*avg, delta=.0004)
