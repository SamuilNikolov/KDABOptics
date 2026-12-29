import unittest
from types import SimpleNamespace

import numpy as np

from .witness_gate import Witness, accepted, witness


class Lens:
    eye = np.zeros(3)

    def project(self, pts):
        return 100.*pts[:, :2]/pts[:, 2:3], pts[:, 2] > 0


class WitnessTest(unittest.TestCase):
    def setUp(self):
        t = np.arange(150)
        self.rows = np.column_stack((t, (t-120.)/30., np.zeros_like(t), np.full_like(t, 12)))
        self.state = np.array([[0., 0., 100.], [1., 0., 0.]])

    def test_only_completed_history(self):
        exact = witness(Lens(), 120, self.state, self.rows)
        self.assertTrue(exact.accepts(.001))
        self.rows[120:, 1:] = np.nan
        self.assertEqual(exact, witness(Lens(), 120, self.state, self.rows))
        self.assertFalse(witness(Lens(), 120, self.state, self.rows[31:]).accepts())
        self.rows[:60, 2] = 4.
        self.assertFalse(witness(Lens(), 120, self.state, self.rows).accepts())

    def test_width_and_depth(self):
        self.rows[:60, 3] *= 1.5
        self.assertFalse(witness(Lens(), 120, self.state, self.rows).accepts())
        self.rows[:60, 3] /= 1.5
        # A proportional change in position and velocity is invisible from a single center.
        self.assertTrue(witness(Lens(), 120, self.state*2., self.rows).accepts())

    def test_repeated_checks_are_two_seconds_apart(self):
        new = SimpleNamespace(slot=300, key=(1, 2))
        checks = {k: Witness(60, 59, .06, .01) for k in (240, 285, 300)}
        proposals = {285: new, 300: new}
        self.assertTrue(accepted('bearing', new, checks, proposals))
        self.assertFalse(accepted('tight', new, checks, proposals))
        self.assertFalse(accepted('repeat', new, checks, proposals))
        proposals[240] = SimpleNamespace(slot=240, key=(1, 3))
        self.assertFalse(accepted('repeat', new, checks, proposals))
        proposals[240] = SimpleNamespace(slot=240, key=(1, 2))
        self.assertTrue(accepted('repeat', new, checks, proposals))
