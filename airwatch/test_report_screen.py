import unittest

import numpy as np

from .report_screen import BITS, reasons, transitions


class ReportScreen(unittest.TestCase):
    def setUp(self):
        self.age = np.full((2, 12), .5)
        self.good = np.ones_like(self.age, bool)
        self.keep = np.full(131, 65535)
        self.d = np.zeros((2, 12, 2))

    def run_filter(self):
        return reasons(self.age, self.keep, self.d, self.good)

    def test_exact_boundary_and_two_endpoints(self):
        self.keep[11] = 1
        self.age[0, 0] = .49
        values = self.run_filter()
        self.assertEqual(values[0, 0], 7)
        self.assertEqual(values[1, 0], 0)
        self.keep[10] = 0
        with self.assertRaises(ValueError):
            self.run_filter()

    def test_signed_thresholds_and_lost_packets(self):
        self.d[0] = [-10., 3.]
        self.d[1] = [10.1, -3.1]
        self.good[:, 2] = False
        self.d[:, 2] = np.nan
        self.age[:, 2] = np.nan
        flags = self.run_filter()
        self.assertFalse(flags[0].any())
        self.assertEqual(flags[1, 2], 0)
        self.assertEqual(flags[1, 0], BITS['height'] | BITS['speed'])

    def test_distinguish_withheld_and_changed(self):
        a = dict(available=np.ones(4, bool), false=np.array([True, True, True, False]))
        b = dict(available=np.array([False, True, True, True]),
                 false=np.array([False, True, False, True]))
        self.assertEqual(transitions(a, b), dict(scheduled=4, available=3, lost=1,
                         false=2, false_dropped=1, false_off=1, false_on=1))
        with self.assertRaises(ValueError):
            transitions(b, a)
