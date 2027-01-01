"""Check physical camera side and the approach sign separately."""
import unittest

import numpy as np

from .view_aspect import aspect, labels
from .view_geometry import PATHS


class Aspect(unittest.TestCase):
    def test_camera_to_right_of_northbound_aircraft(self):
        # Camera east of aircraft, ahead and then behind. Ray points from camera to target.
        u = np.array([0., 1.])
        self.assertEqual(aspect(np.array([-1., -2.]), u), (-1, -1))
        self.assertEqual(aspect(np.array([-1., 2.]), u), (1, 1))
        self.assertEqual(aspect(np.array([1., -2.]), u), (1, -1))
        self.assertEqual(aspect(np.array([1., 2.]), u), (-1, 1))

    def test_reject_undefined_direction(self):
        for ray in ([0., 1.], [1., 0.], [0., 0.], [1., np.nan]):
            with self.assertRaises(ValueError):
                aspect(np.array(ray), np.array([0., 1.]))

    def test_planned_paths(self):
        pairs = [labels(i) for i in range(len(PATHS))]
        self.assertEqual(len(pairs), 10)
        for i, (near, oblique) in enumerate(pairs):
            self.assertEqual(near, oblique)
            self.assertEqual(near[1], -1 if i < 5 else 1)
        self.assertEqual({a for a, _ in pairs}, {(s, d) for s in (-1, 1) for d in (-1, 1)})
