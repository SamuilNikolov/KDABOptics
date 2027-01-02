import unittest

import numpy as np

from .projection_true_time import ARMS, Lock, SHAPE, choose, contrast, summary
from .projection_true_time_reference import nearest, project, reference_times


class TimestampReplay(unittest.TestCase):
    def test_exact_timestamp_and_estimate(self):
        test = [72, 73, 74, 75, 76, 77]
        self.assertEqual(reference_times(test, 3, .45, .0, 0), (76, 75))
        self.assertEqual(reference_times(test, 3, .45, .0, 1), (76, 72))
        self.assertEqual(reference_times(test, 3, .45, .04, 0), (76, 76))
        self.assertEqual(nearest([75], 3, 2550, 1000), 75)
        self.assertEqual(nearest([75], 3, 2551, 1000), -1)
        self.assertEqual(nearest([60], 3, 1999, 1000), -1)
        self.assertEqual(nearest([91], 3, 3000, 1000), -1)
        self.assertEqual(nearest([89, 91], 3, 3000, 1000), 89)
        self.assertEqual(nearest([], 3, 3000, 1000), -1)

    def test_no_reacquisition_or_reuse_of_lost_packets(self):
        age, keep = np.full(SHAPE, .5), np.ones(SHAPE, bool)
        keep[0, 0] = False
        slots = np.array([75, 104, 106])
        selected, code = choose(Lock(1, 'used', 50, 0), slots, age, keep)
        self.assertEqual(tuple(selected[0, :3]), (-1, 104, -1))
        self.assertEqual(tuple(code[0, :3]), (1, 0, 7))
        rejected, _ = choose(Lock(None, 'ambiguous', 50, 50), slots, age, keep)
        self.assertTrue((rejected == -1).all())

    def test_calibrated_directions(self):
        camera = dict(enu=[0, 0, 0], forward=[0, 1, 0], right=[1, 0, 0], up=[0, 0, 1],
                      cx=639.5, cy=639.5, f_px=1500.)
        args = camera, (0, 1500, 10, 0), (0, 1)
        self.assertEqual(project(*args, 'right', 25), (664.5, 349.5))
        self.assertEqual(project(*args, 'right', -25), (614.5, 349.5))
        self.assertIsNone(project(*args, 'right', 640))
        self.assertIsNone(project(*args, 'along', -1500))

    def test_window_membership_and_quiet_selection(self):
        frames = np.full((4, 6, 4), 75, int)
        masks = np.full((4, len(ARMS), 6), 15, int)
        alarms = np.zeros_like(masks, dtype=bool)
        frames[1::2] += 1
        masks[1, :, 0] = 1
        masks[0, :, 1] = 1
        masks[1, :, 2] = 7
        j = ARMS.index(('along', 25))
        alarms[0, j, 3] = True
        alarms[1, j, 4] = True
        alarms[0, 0, 4] = True
        result, paired = summary(frames, masks, alarms, np.array([0, 0, 0, 1, 1, 2]))
        row, = [r for r in result if r['clock'] == 'shared' and r['axis'] == 'along' and r['shift_m'] == 25]
        self.assertEqual([row[k] for k in ('estimated_only', 'exact_only', 'different_reports')], [1, 1, 1])
        self.assertEqual([row['common_'+k] for k in ('n', 'gain', 'loss')], [3, 1, 1])
        self.assertEqual([row['quiet_'+k] for k in ('n', 'gain', 'loss')], [2, 0, 1])
        quiet, = [r for r in paired if r['axis'] == 'along' and r['shift_m'] == 25 and r['scope'] == 'quiet']
        self.assertEqual((quiet['estimated_n'], quiet['estimated_loss'], quiet['exact_loss']), (2, 1, 0))
        self.assertEqual(quiet['pooled_pp'], 50.)
        frames[1] = frames[0]
        with self.assertRaises(ValueError):
            summary(frames, masks, alarms, np.arange(6))

    def test_unequal_passages(self):
        d, p = np.array([-1, 1, 0, 0]), np.array([0, 1, 1, 1])
        result = contrast(d, p >= 0, p)
        self.assertEqual((result['pooled_pp'], result['equal_pp']), (0., -33.333333))
        self.assertEqual((result['omit_low_pp'], result['omit_high_pp']), (-100., 33.333333))
        self.assertEqual(contrast(d, p == 0, p)['omit_low_pp'], '')
        self.assertEqual(contrast(d, p < 0, p)['pooled_pp'], '')
