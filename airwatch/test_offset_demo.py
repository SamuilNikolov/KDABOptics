import unittest
from types import SimpleNamespace

import numpy as np

from .offset_demo import offsets, outcome, phase, state_now


class OffsetDemo(unittest.TestCase):
    def test_window_visibility(self):
        for slot, want in [(89, (0, 0)), (90, (0, 1)), (179, (0, 3)), (180, (0, 4)),
                           (209, (0, 4)), (210, (1, 1)), (300, (1, 4)), (330, (2, 1)),
                           (419, (2, 3)), (420, (2, 4)), (479, (2, 4))]:
            self.assertEqual(phase(slot), want)
            self.assertEqual(phase(slot, True), want if slot < 180 else (0, 4))
        with self.assertRaises(ValueError):
            phase(480)

    def test_blank_states(self):
        p = SimpleNamespace(state=np.ones((131, 6)), status=np.zeros(131))
        p.status[1] = 4
        for slot in (44, 48, 49, 50, 438, 479):
            self.assertIsNone(state_now(p, slot)[0])
        for slot in (45, 47, 51, 435, 437):
            self.assertIsNotNone(state_now(p, slot)[0])

    def test_unusable_lost_and_threshold(self):
        state = np.zeros((131, 6))
        age = np.full((1, 12), .45)
        keep = np.ones_like(age, bool)
        keep[0, 1:4] = False
        packets = np.zeros((1, 12, 4))
        packets[0, 4:8, 0] = -6
        packets[0, 8:, 0] = 5
        direction = np.zeros((1, 12, 2))
        direction[:, :, 0] = 1.
        _, code, delta, means = offsets(state, (age, keep, packets, direction), 0)
        self.assertEqual(code.tolist(), [0, 1, 1, 1]+[0]*8)
        self.assertTrue(np.isnan(delta[1:4]).all())
        p = SimpleNamespace(means=means)
        self.assertEqual(outcome(p, 0)[0], 'Withheld')
        self.assertEqual(outcome(p, 1)[:2], ('19.0 m', 'Missed'))
        self.assertEqual(outcome(p, 2)[:2], ('20.0 m', 'Flagged'))
        age[0, 9] = .55
        with self.assertRaises(ValueError):
            offsets(state, (age, keep, packets, direction), 0)
