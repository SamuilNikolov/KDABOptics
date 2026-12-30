"""Keep the optical input contract and displacement calculations testable without UE."""
import unittest

import numpy as np

from .flight_inference import validate
from .flight_pilot_score import ARMS, simulate, totals
from .novel_motion import TIMES
from .pixel_clock import noise


class Pilot(unittest.TestCase):
    def test_isolated_aperture(self):
        names = ('enu', 'forward', 'right', 'up', 'height', 'fov', 'projection', 'fit',
                 'cx', 'cy', 'k', 'f_px')
        camera = dict.fromkeys(names, 0)
        frames = [[n, 10*n, 10, 4+n] for n in range(480)]
        meta = dict(edge=1280, cameras={'cam0': camera}, frames=frames)
        validate(meta)
        for bad in (dict(meta, aircraft={}), dict(meta, frames=frames[:-1]),
                    dict(meta, cameras={'cam0': dict(camera, poses={})})):
            with self.assertRaises(ValueError):
                validate(bad)

    def test_lag_and_axes(self):
        pos = np.column_stack((TIMES*50, TIMES*0, TIMES*2))
        a = simulate(pos, noise(3), .5)
        b = simulate(pos, noise(3), .6)
        np.testing.assert_allclose(a[1][..., 0]-b[1][..., 0], 5.)
        np.testing.assert_allclose(a[3][0, ..., 0]-b[3][0, ..., 0], 5.)
        for k, (axis, m) in enumerate(ARMS):
            delta = a[3][k]-a[3][0]
            np.testing.assert_allclose(delta[..., 0], m if axis == 'along' else 0.)
            np.testing.assert_allclose(delta[..., 1], -m if axis == 'right' else 0.)
            np.testing.assert_allclose(delta[..., 2], 0.)

    def test_count_only_matched_transitions(self):
        values = np.zeros((5, 1, 3, 2))
        values[0, 0, 0, 0] = 5.
        values[1, 0, 1:, 0] = 6.
        masks = np.full((5, 1, 3), 15)
        masks[1, 0, 2] = 3
        group = list(totals(values, masks))[1]
        self.assertEqual((group['usable'], group['paired'], group['warnings']), (3, 2, 2))
        self.assertEqual((group['new'], group['cleared']), (1, 1))
