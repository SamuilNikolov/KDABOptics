"""Independent geometric invariants and regression checks for the analytical panel."""
from pathlib import Path
import tempfile
import unittest

import numpy as np

from .pixel_clock import noise
from .view_geometry import (CONDITIONS, PATHS, SEED_OFFSET, calculate, check, geometry,
                            interpolate, trial, windows)


class ExactImages(unittest.TestCase):
    def test_midpoint_course_and_sensor(self):
        for i, (_, speed, _) in enumerate(PATHS):
            path, lenses = geometry(i)
            heading = path[241, :2]-path[239, :2]
            heading /= np.linalg.norm(heading)
            for lens, angle in zip(lenses, (8., 39.)):
                d = path[240, :2]-lens.eye[:2]
                self.assertAlmostEqual(np.linalg.norm(d), speed*43.)
                cosine = d@heading/np.linalg.norm(d)
                self.assertAlmostEqual(np.rad2deg(np.arccos(abs(cosine))), angle, places=7)
                self.assertEqual(cosine > 0., i >= 5)
                pixels, inside = lens.project(path)
                self.assertTrue(inside.all())
                self.assertGreater(([640., 360.]-abs(pixels-[639.5, 359.5])).min(), 100.)
                self.assertFalse(lens.project(lens.eye-lens.forward)[1])

    def test_radial_invariance_and_screen_orientation(self):
        lens = geometry(0)[1][1]
        point = lens.eye+1000*lens.forward+10*lens.right
        uv, inside = lens.project(point)
        self.assertTrue(inside)
        np.testing.assert_allclose(uv, [639.5+.01*lens.f, 359.5])
        self.assertLess(lens.down[2], 0.)
        np.testing.assert_allclose(uv, lens.project(lens.eye+3.*(point-lens.eye))[0])

    def test_clocks_and_coordinates(self):
        path, _ = geometry(9)
        draws = noise(SEED_OFFSET+9)
        exact, known, nominal, late, receipt = [trial(path, draws, key) for key in CONDITIONS]
        np.testing.assert_allclose(exact[0][0], exact[1])
        np.testing.assert_allclose(known[0]-exact[0], np.broadcast_to(draws.noise[..., :3], exact[0].shape))
        np.testing.assert_equal(known[1], exact[1])
        np.testing.assert_equal(nominal[1], late[1])
        np.testing.assert_equal(nominal[0], receipt[0])
        np.testing.assert_equal(known[0], nominal[0])
        np.testing.assert_equal(receipt[1][0], path[90:450:30])
        np.testing.assert_equal(nominal[1][0], path[75:435:30])
        with self.assertRaises(ValueError):
            trial(path, draws, 'unknown')
        with self.assertRaises(ValueError):
            interpolate(path, np.array([-1.]))

    def test_masks_and_zero_error(self):
        d, m = windows(0, 'geometry')
        keep = noise(SEED_OFFSET).retained.reshape(96, 3, 4)
        mask = (keep*[1, 2, 4, 8]).sum(axis=-1)
        np.testing.assert_equal(m[0, 0], mask)
        np.testing.assert_equal(m[0, 1], mask)
        np.testing.assert_equal(np.isfinite(d[0, 0, ..., 0]), keep.sum(axis=-1) >= 2)
        np.testing.assert_equal(np.nan_to_num(d[0]), 0.)

    def test_public_regeneration(self):
        tables = calculate()
        self.assertEqual([len(x) for x in tables.values()], [50, 20])
        check(Path(__file__).resolve().parents[1]/'docs'/'metrics', tables)
        with tempfile.TemporaryDirectory() as tmp:
            name = next(iter(tables))
            (Path(tmp)/name).write_text('condition,axis\nwrong,record\n')
            with self.assertRaises(ValueError):
                check(Path(tmp), tables)


if __name__ == '__main__':
    unittest.main()
