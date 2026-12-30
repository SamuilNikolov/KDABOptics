"""Flyby motion, shutter identity and pilot isolation."""
from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from optics import axes
from .flight_pilot import Flyby, valid_camera
from .novel_motion import (PILOT, TIMES, flight, matches, optical_metadata, orientation_gap,
                           point_camera)


class Motion(unittest.TestCase):
    def test_derivative_and_constant_speed(self):
        for rate in (0., .3, -.5):
            spec = replace(PILOT, yaw_rate_dps=rate)
            pos, v, hpr = flight(spec, np.zeros(3))
            self.assertEqual(len(pos), 480)
            np.testing.assert_allclose(np.diff(pos, axis=0)*30, .5*(v[1:]+v[:-1]), atol=1.e-6)
            np.testing.assert_allclose(np.linalg.norm(v[:, :2], axis=1), spec.speed_mps)
            np.testing.assert_allclose(np.diff(hpr[:, 0]), rate/30)
            self.assertAlmostEqual(np.linalg.norm(pos[240, :2]), spec.range_m)
            self.assertAlmostEqual(pos[240, 2], spec.rise_m)
            self.assertTrue(np.all(np.sign(hpr[:, 2]) == np.sign(rate)))
            self.assertAlmostEqual(orientation_gap([359.99, 0, 0], [.01, 0, 0]), .02)

    def test_fixed_view_and_camera_boundary(self):
        x, _, _ = flight(PILOT, np.zeros(3))
        head, pitch = point_camera(np.zeros(3), x)
        rot = axes(head, pitch)
        q = x @ rot.T
        uv = 640*q[:, 1:]/q[:, :1]/np.tan(np.radians(PILOT.fov_deg/2))
        self.assertTrue((abs(uv) < [520., 245.]).all())
        cam = dict(enu=[0, 0, 0], forward=rot[0].tolist(), right=rot[1].tolist(), up=rot[2].tolist(),
                   height=720, projection=1, fit=1, cx=639.5, cy=639.5, k=[0.]*4, f_px=3900.,
                   fov=PILOT.fov_deg, aircraft='forbidden', poses='forbidden')
        meta = optical_metadata(1280, cam, [])
        self.assertEqual(set(meta), {'cameras', 'edge', 'frames'})
        self.assertFalse({'aircraft', 'poses'} & meta['cameras']['cam0'].keys())
        self.assertTrue(valid_camera(dict(meta, active_sensors=1, settled=True), np.zeros(3),
                                     head, pitch, PILOT.fov_deg))
        self.assertFalse(valid_camera(dict(meta, active_sensors=1, settled=True), np.ones(3),
                                      head, pitch, PILOT.fov_deg))
        del meta['cameras']['cam0']['height']
        self.assertFalse(valid_camera(dict(meta, active_sensors=1, settled=True), np.zeros(3),
                                      head, pitch, PILOT.fov_deg))

    def test_must_acknowledge_pose_and_seek(self):
        p = PILOT
        row = dict(source='override', animation_source='manual', enu=[1., 2., 3.],
                   heading_pitch_roll=[0., 0., 0.], gear=p.gear, rpm=p.rpm)
        meta = dict(settled=True, step_hz=30, rate=0., time_s=10., seek_stamp=11,
                    poses=dict(applied_s={p.actor: 12}), aircraft={p.actor: row})
        args = (p.actor, 11, 12, 10., [1., 2., 3.], [0., 0., 0.], p.gear, p.rpm)
        self.assertTrue(matches(meta, *args))
        self.assertFalse(matches(dict(meta, seek_stamp=10), *args))
        self.assertFalse(matches(dict(meta, poses=dict(applied_s={})), *args))
        for bad in (dict(meta, rejected=1), dict(meta, time_s=10.05),
                    dict(meta, aircraft={p.actor: dict(row, rpm=0.)}),
                    dict(meta, aircraft={p.actor: dict(row, enu=[1., 2., 3.06])})):
            with self.assertRaises(ValueError):
                matches(bad, *args)

    def test_local_command_order_and_second_confirmation(self):
        trial = Flyby(None, lambda: None, PILOT, [0, 0, 0], 'high-noon')
        with patch.object(trial, 'send', side_effect=[11, 12, 13]) as send:
            with patch('airwatch.flight_pilot.matches', side_effect=[False, True, False, True, True]):
                with patch('airwatch.flight_pilot.time.monotonic', return_value=0.):
                    sub = SimpleNamespace(read=lambda *a, **k: SimpleNamespace(meta={}))
                    _, seek, pose = trial.exposure(sub, 1, PILOT.start_s+TIMES[1])
            self.assertEqual([x.args[0] for x in send.call_args_list], ['replay', 'truth', 'animation'])
            self.assertEqual((seek, pose), (11, 12))
            self.assertIn('-OpticsStreamTruth', trial.flags(None))
