import unittest

import numpy as np

from flight import Fleet
from .stress_noise import transform, circuit
from .startup_controls import packets


class StressTests(unittest.TestCase):
    def test_recolor_deterministic_and_causal(self):
        rng = np.random.default_rng(5)
        x = rng.normal(size=(100,3))
        t = np.arange(100)*.2+rng.uniform(-.01,.01,100)
        np.testing.assert_allclose(transform(x,t,.9),x,atol=1.e-12)
        out = transform(x,t,.4)
        np.testing.assert_allclose(out[:70],transform(x[:70],t[:70],.4))
        with self.assertRaises(ValueError):
            transform(x,t,1.)

    def test_reuse_original_innovations(self):
        fleet = Fleet()
        previous = list(packets(fleet,'DA42',8,'short_memory'))
        new = list(circuit(fleet,'DA42',8,'quick6'))
        a = np.array([p.point for p in previous])
        b = np.array([p.point for p in new])
        t = np.array([p.stamp for p in new])
        # Startup circuits are indexed in actor-local time. Fleet.at adds a
        # multi-aircraft traffic offset, so remove it for this independent check.
        truth = fleet.at(t-fleet.info['DA42']['offset'])['DA42'][:,:3]
        np.testing.assert_allclose(b-truth,2.*(a-truth),atol=1.e-8,rtol=0.)
        np.testing.assert_array_equal([p.observation['ray_enu'] for p in new],
                                      [p.observation['ray_enu'] for p in previous])
