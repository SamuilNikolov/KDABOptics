import unittest
from types import SimpleNamespace

import numpy as np

from .anchor_depth import Batch, adjust, geometry, train


class AnchorDepthTest(unittest.TestCase):
    def test_groups_and_held_out_flight(self):
        def block(i, seed, y, n, sky='clear'):
            return Batch(i, seed, 0., sky, np.ones((n, 9)), np.full(n, y))
        rows = [block(1, 'one', 0., 600), block(2, 'two', 2., 10),
                block(3, 'two', 4., 80), block(4, 'test', 99., 10),
                block(5, 'one', 9., 30, 'rain')]
        m = train(rows, 'test', 'clear')
        self.assertAlmostEqual(m['mean'], 1.5)
        self.assertEqual(m['takes'], [1, 2, 3])
        self.assertEqual(m['frames'], 690)
        with self.assertRaises(ValueError):
            train(rows, 'test', 'rain')

    def test_axis_and_bound(self):
        cams = [SimpleNamespace(eye=np.array([x, 0., 0.]), f=500.) for x in (-20., 20.)]
        points = np.array([[0., 0., 1000.]])
        pixels = np.ones((2, 1, 6))
        pixels[..., 4:] = [40., 12.]
        f = geometry(cams, pixels, points)
        np.testing.assert_allclose(f.axis, [[0., 0., 1.]])
        for sign in (-1., 1.):
            result = adjust(points, f, {'median': sign}, 'median')
            self.assertAlmostEqual(result[0, 2], 1000.+sign*12.)
        with self.assertRaises(ValueError):
            geometry([cams[0], cams[0]], pixels, points)
