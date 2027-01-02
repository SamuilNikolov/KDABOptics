"""Optional comparison with the simulation estimator using constructed rays only."""
from fractions import Fraction
import unittest

import numpy as np

from .projection_vector import fit
from .rooftop_first_sign import estimate
from .test_rooftop_first_sign import view


class FirstSignComparison(unittest.TestCase):
    def test_svd_on_tilted_views(self):
        rng = np.random.default_rng(722)
        # A roll and a downward tilt. The same row/column pair can give different bearings.
        cameras = (view([[.8, 0, .6], [.6, 0, -.8], [0, 1, 0]]),
                   view([[1, 0, 0], [0, -.6, -.8], [0, .8, -.6]]))
        for cam in cameras:
            for n in range(2, 13):
                uv = rng.integers(300, 1900, size=(8, n, 2))
                uv[:, 0, 0], uv[:, 1, 0] = 400, 1800
                uv[:, :2, 1] = 1100
                pixels = np.concatenate((uv-1100, np.full((8, n, 1), 1000)), axis=-1)
                rays = pixels @ np.array(cam.axes, dtype=float)
                b = rays[:, :, :2]/np.linalg.norm(rays[:, :, :2], axis=-1, keepdims=True)
                # Create different distances and measurement errors on each ray.
                pos = (b*rng.uniform(1000, 5000, size=(8, n, 1))
                       + rng.normal(0, 3, size=b.shape) + [25, 0])
                pos = np.rint((pos+[10, 20])*1000).astype(int)
                z = ((pos/1000-[10, 20])*b[..., ::-1]*[1, -1]).sum(axis=-1)
                reference = fit(b, z, np.ones_like(z, dtype=bool))
                self.assertTrue(np.all(reference[:, 3] > .1))
                for anchors, reports, expected in zip(uv, pos, reference, strict=True):
                    pairs = [(tuple(map(int, xy)), tuple(Fraction(int(x), 1000) for x in en))
                             for xy, en in zip(anchors, reports, strict=True)]
                    reason, result = estimate(cam, pairs)
                    self.assertIsNone(reason)
                    np.testing.assert_allclose(np.array(result, dtype=float), expected[:2], atol=1e-9, rtol=0)
