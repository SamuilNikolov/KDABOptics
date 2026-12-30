import csv
from pathlib import Path
import unittest

import numpy as np

from .pilot_envelope import overlap, width_bound


class PilotEnvelopeTests(unittest.TestCase):
    def test_sphere_contains_random_projections(self):
        rng = np.random.default_rng(535)
        for _ in range(10):
            basis = np.linalg.qr(rng.normal(size=(3, 3)))[0]
            rays = rng.uniform([100, -25, -10], [1000, 25, 10], (30, 3)) @ basis
            radius, focal = 8., 3930.
            limit = width_bound(rays, basis, focal, radius)
            local = rng.normal(size=(200, 3))
            local *= radius/np.linalg.norm(local, axis=1, keepdims=True)
            z, x, _ = ((rays[:, None, :]+local) @ basis.T).transpose(2, 0, 1)
            self.assertTrue((np.ptp(focal*x/z, axis=1) <= limit).all())

    def test_limit_at_center(self):
        result = width_bound(np.array([[100., 0, 0]]), np.eye(3), 500., 2.)
        self.assertAlmostEqual(result[0], 2000./98.)
        with self.assertRaises(ValueError):
            width_bound(np.array([[2., 0, 0]]), np.eye(3), 500., 2.)

    def test_overlap(self):
        a = np.array([[0, 0, 2, 4]]*3)
        b = np.array([[0, 0, 2, 4], [3, 0, 2, 4], [1, 0, 2, 4]])
        np.testing.assert_allclose(overlap(a, b), [1., 0., 1./3])
        with self.assertRaises(ValueError):
            overlap(a, b*0)

    def test_table_matches_existing_pilot(self):
        from .geometry import accept_outline
        ideal = (np.array([0., 1., 0., 0., 0.]), 5)
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'pilot_envelope.csv').open(encoding='utf8') as f:
            data = list(csv.DictReader(f))
        with (root/'flight_pilot.csv').open(encoding='utf8') as f:
            prior = {r['profile']: r for r in csv.DictReader(f)}
        self.assertEqual(len(data), 5)
        for r in data:
            self.assertEqual(r['above_bound'], r['observations'])
            self.assertGreater(float(r['width_over_bound_min']), 1.)
            self.assertGreater(float(r['width_ratio_min']), 1.)
            self.assertFalse(accept_outline(ideal, 10, float(r['hull_width_px_max'])))
            if r['subset'] == 'DA42':
                self.assertTrue(accept_outline(ideal, 10, float(r['box_width_px_min'])))
            if r['subset'] == 'all':
                old = prior[r['profile']]
                for key, field in [('observations', 'observed'), ('called_DA42', 'wrong'),
                                   ('withheld', 'withheld'), ('correct', 'correct')]:
                    self.assertEqual(r[key], old[field])
                self.assertAlmostEqual(float(r['anchor_px_median']), float(old['median_anchor_px']),
                                       delta=6.e-6)
