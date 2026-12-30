"""Protocol invariants that require neither private recordings nor a renderer."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from .novel_motion import flight, point_camera
from .view_panel import (ARMS, AZIMUTH, MODELS, ROOF, VIEWS, axes, guard, project,
                         scenario, schedule, separation, signals)
from .view_panel_capture import folder, next_attempt


class ViewPanelTests(unittest.TestCase):
    def test_schedule_balances_views_and_models(self):
        order = list(schedule())
        self.assertEqual(len(order), 20)
        self.assertEqual(set(order), {(i, v) for i in range(10) for v in VIEWS})
        self.assertEqual(sum(v == 'near' for _, v in order[::2]), 5)
        for j in range(len(MODELS)):
            for idx in (j, j+5):
                spec, eyes = scenario(idx)
                self.assertEqual(spec.actor, MODELS[j])
                self.assertEqual(spec.climb_mps > 0, idx >= 5)
                np.testing.assert_equal(eyes[VIEWS[idx % 2]], ROOF)
        for i in (-1, len(AZIMUTH)):
            with self.assertRaises(ValueError):
                scenario(i)

    def test_midpoint_aspect_and_extrema(self):
        for i in range(10):
            spec, eyes = scenario(i)
            x, v, _ = flight(spec, ROOF)
            for view, expected in zip(VIEWS, (8., 39.)):
                d = x-eyes[view]
                horizontal = np.linalg.norm(d[:, :2], axis=1)
                self.assertAlmostEqual(horizontal[240], spec.range_m)
                cosine = (v[:, :2]*d[:, :2]).sum(1)/(horizontal*spec.speed_mps)
                self.assertTrue(((cosine > 0) == (i >= 5)).all())
                self.assertAlmostEqual(np.degrees(np.arccos(abs(cosine[240]))), expected)
                uv, depth = project(x, eyes[view], axes(*point_camera(eyes[view], x)))
                self.assertGreater(depth.min(), 0.)
                self.assertGreater(([640., 360.]-abs(uv)).min(), 100.)

    def test_open_vs_closed(self):
        x = np.array([[0., 0.], [1., 0.]])
        y = x+np.array([0., 10.])
        y = np.vstack([y, [[2., 10.], [3., 10.], [4., 10.]]])
        self.assertEqual(separation(x, y), 9.)
        self.assertEqual(separation(x, y, True), 7.5)

    def test_paired_packet_design(self):
        result = signals(0)
        self.assertEqual(result['kept'].shape, (96, 12))
        self.assertEqual(result['nominal_reports'].shape, (5, 96, 12, 3))
        np.testing.assert_equal(result['nominal_reports'], result['receipt_reports'])
        np.testing.assert_equal(result['nominal_estimate_s'], result['late100_estimate_s'])
        np.testing.assert_allclose(result['nominal_epoch_s']-result['late100_epoch_s'], .1)
        self.assertFalse(np.array_equal(result['kept'], signals(1)['kept']))
        for arm, (axis, m) in enumerate(ARMS):
            change = result['nominal_reports'][arm]-result['nominal_reports'][0]
            np.testing.assert_allclose(np.linalg.norm(change, axis=-1), abs(m))
            direction = result['nominal_direction']
            if axis == 'right':
                direction = direction[..., ::-1]*[1., -1.]
            np.testing.assert_allclose(change[..., :2], direction*m, atol=1.e-10)

    def test_one_explicit_retry_never_replaces_a_completed_take(self):
        with TemporaryDirectory() as tmp:
            base = folder(Path(tmp), 0, 'near')
            one, fresh = next_attempt(base)
            self.assertTrue(fresh)
            one.mkdir(parents=True)
            with self.assertRaises(ValueError):
                next_attempt(base)
            two, fresh = next_attempt(base, True)
            self.assertTrue(fresh)
            two.mkdir()
            with self.assertRaises(ValueError):
                next_attempt(base, True)
            (two/'complete.local.json').touch()
            self.assertEqual(next_attempt(base), (two, False))
            (one/'complete.local.json').touch()
            with self.assertRaises(ValueError):
                next_attempt(base)

    def test_preflight_safety(self):
        now = datetime.now(timezone.utc)
        with TemporaryDirectory() as tmp, patch('airwatch.view_panel.ROOT', Path(tmp)):
            root = Path(tmp)/'Results'/'panel'
            with self.assertRaises(ValueError):
                guard(Path(tmp), [], now+timedelta(days=1))
            with self.assertRaises(InterruptedError):
                guard(root, [], now+timedelta(seconds=30), 60)
            guard(root, [Path(tmp)], now+timedelta(days=1))
            (Path(tmp)/'STOP').touch()
            with self.assertRaises(InterruptedError):
                guard(root, [Path(tmp)], now+timedelta(days=1))


if __name__ == '__main__':
    unittest.main()
