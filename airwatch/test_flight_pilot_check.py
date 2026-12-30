"""Exercise path separation and frame checks without requiring the simulator."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .flight_pilot_check import separation, stream
from .novel_motion import COUNT


class Checks(unittest.TestCase):
    def test_lower_bound_includes_unsampled_points(self):
        flight = np.array([[0., 0., 1.], [1., 0., 1.]])
        circuit = np.array([[.5, 1., 0.], [.5, -1., 0.]])
        sample, lower = separation(flight, circuit)
        self.assertAlmostEqual(sample, 1.5)
        self.assertEqual(lower, 0.)
        _, lower = separation(flight+[0, 0, 20], circuit)
        self.assertGreater(lower, 19.)
        self.assertLessEqual(lower, 21.)

    def test_time_and_image_membership(self):
        with TemporaryDirectory() as tmp:
            file = Path(tmp)/'frames.mjpg'
            jpeg = b'\xff\xd8fake\xff\xd9'
            file.write_bytes(jpeg*COUNT)
            n = len(jpeg)
            index = [[k, k*n, n, k+4] for k in range(COUNT)]
            stream(file, index)
            for bad in (index[:-1], [[0, 0, n, 5]]+index[1:], [[0, 0, n+1, 4]]+index[1:]):
                with self.assertRaises(ValueError):
                    stream(file, bad)
            file.write_bytes(jpeg*COUNT+b'noise')
            with self.assertRaisesRegex(ValueError, 'unindexed'):
                stream(file, index)
