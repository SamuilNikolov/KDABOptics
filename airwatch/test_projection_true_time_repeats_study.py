"""Generated comparisons check grouping and direction before using any private inputs."""
from itertools import product
import unittest

import numpy as np

from .projection_true_time_repeats_study import PANEL, contrasts, describe, direct_slots, tally


class RepeatedTimingReplay(unittest.TestCase):
    def test_all_cell_assignments(self):
        possibilities = list(product((1, 2), repeat=4))
        code = np.ones((4,3,1,16), 'u1')
        mask = np.full_like(code, 15)
        code[:,1,0] = np.asarray(possibilities).T
        totals = tally(mask, code)
        self.assertEqual(totals['along', 'matched'][0], 16)
        self.assertEqual(totals['along', 'difference'][0], 0)
        self.assertEqual(totals['along', 'estimated_lost'][0], 4)
        one = np.ones((4,3,1,1), 'u1')
        states = {(1,1): 'quiet', (1,2): 'gained', (2,1): 'lost', (2,2): 'persistent'}
        for a,b,c,d in possibilities:
            one[:,1,0,0] = (a,b,c,d)
            cell = tally(mask[..., :1], one)
            self.assertEqual(cell['along', states[a,c]+'_'+states[b,d]][0], 1)
            self.assertEqual(cell['along', 'difference'][0], (d-b)-(c-a))

    def test_membership_missing_control_and_shift(self):
        code = np.ones((4,3,1,5), 'u1')
        mask = np.full_like(code, 15)
        mask[0,:,0,0] = 3
        mask[1,:,0,1] = 4
        code[1,:,0,1] = 0
        code[2,0,0,2] = 2
        mask[3,1,0,3] = 7
        code[0,1,0,4] = 2
        totals = tally(mask, code)
        self.assertEqual(totals['control', 'matched'][0], 3)
        self.assertEqual(totals['control', 'quiet_quiet'][0], 2)
        self.assertEqual(totals['right', 'matched'][0], 2)
        self.assertEqual(totals['along', 'matched'][0], 1)
        self.assertEqual(totals['along', 'lost_quiet'][0], 1)
        code[1,2,0,1] = 2
        with self.assertRaises(ValueError):
            tally(mask, code)

    def test_mean_of_ratios_and_original_exclusion(self):
        n = np.full((9, PANEL), 100)
        n[0,1::2] = 10
        x = np.zeros_like(n)
        x[0,1:] = 10
        rates = contrasts(x, n)
        self.assertAlmostEqual(rates['equal_pp'][1], 100/9)
        self.assertAlmostEqual(rates['pooled_pp'][1], 1000/810)
        self.assertAlmostEqual(describe(rates['pooled_pp'])['average'], (1000/810+1000/900)/2)
        self.assertNotAlmostEqual(describe(rates['pooled_pp'])['average'], 1000/855)
        self.assertEqual(describe(rates['equal_pp'])['higher'], 64)
        n[0,0] = 0
        with self.assertRaisesRegex(ValueError, 'empty passage'):
            contrasts(x, n)

    def test_closest_available_frame(self):
        points = np.full((480,2), np.nan)
        points[[74,76,108,136]] = 5
        age = np.full((1,12), .5)
        retained = np.ones_like(age, bool)
        retained[0,2] = False
        frames = direct_slots(points, age, retained)
        self.assertEqual(frames[0].tolist(), [74]+[-1]*11)
