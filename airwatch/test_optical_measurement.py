"""Numerical examples for the optical methods. No weights or recordings required."""
import unittest
from pathlib import Path

import cv2
import numpy as np

from .geometry import describe
from .images import Sweep, fill_batch
from .infer import Box, Track, Tracker, decode
from .optical_measurement import count
from .report_projection import select
from .reserve_protocol import options


class MockLens:
    w, h = 1280, 720
    eye = np.zeros(3)

    @staticmethod
    def rays(pixel):
        return np.array([0., 1., 0.]), True


class OpticalMeasurement(unittest.TestCase):
    def test_paper_describes_detector_and_selection(self):
        body = (Path(__file__).resolve().parents[1]/'paper/sections/design.tex').read_text(encoding='utf8')
        for phrase in (r'Four convolutional layers processed $96\times56$ pixel patches',
                       r'exposures nearest 0.6 and 1.2~s earlier', 'one foreground logit',
                       '220~ms', 'same two-dimensional residual magnitudes',
                       'slots 0 through 59', 'at least 15 appearances and a strict lead',
                       'Selection used neither reports nor type calls'):
            self.assertIn(phrase, body)

    def test_change_at_regular_exposures(self):
        # A monotone ramp makes the shorter lag visible. A second pixel
        # repeats its current value only at the longer lag.
        guarded = Sweep(options('guarded')['sweep'])
        basic = Sweep()
        for i in range(37):
            image = np.full((8, 8), i, dtype='u1')
            if i in (0, 19):
                image[0, 0] = 36
            simple = basic.update(image, i/30)
            guarded.update(image, i/30)
            if i == 35:
                self.assertEqual(guarded.raw[1][1, 1], 6)
        self.assertEqual(simple[1][1, 1], 6)
        self.assertEqual(guarded.raw[1][1, 1], 18)
        self.assertEqual(simple[1][0, 0], 0)
        self.assertEqual(guarded.raw[1][0, 0], 0)
        self.assertEqual(guarded.short_planes()[1][1, 1], 6)

    def test_contrast_and_change_channels(self):
        # Unit sampling scale at the patch center gives an identity warp.
        gray = np.full((56, 96), 100, 'u1')
        gray[20:35, 40:56] = 180
        change = np.full_like(gray, 9)
        change[:, 0] = 255
        dst = np.empty((1, 2, 56, 96), 'f')
        for example in (gray, np.full_like(gray, 123)):
            fill_batch(dst, (example, change), [(47.5, 27.5, 64)])
            high = example.astype(float) - cv2.GaussianBlur(example, (11, 11), 2.2)
            expected = np.stack((high, .55*change)) / max(3., high.std())
            np.testing.assert_allclose(dst[0], np.clip(expected, -5., 5.), atol=1e-6)

    def test_box_and_anchor_have_distinct_offsets(self):
        row = np.zeros((1, 15))
        row[0, 6:10] = [1., -1., -.5, .5]
        box, = decode([(100, 200, 96)], row)
        np.testing.assert_allclose(box.center, [112, 188])
        np.testing.assert_allclose(box.anchor, [92, 208])
        # Only the sum of the five foreground probabilities matters here.
        tracker = Tracker()
        for i in range(3):
            tracks = tracker.step(i/30, [box])
            self.assertEqual(len(tracks), int(i == 2))
        self.assertEqual(tracker.step(.42, []), [])
        self.assertEqual(tracker.tracks, [])

    def test_joint_residual_weights_and_lookback(self):
        # Independent calculation with normal equations. The outlying x
        # observation must also change the weight used for its y coordinate.
        t = np.arange(-6, 1)/30
        y = np.array([[30, 42], [31, 44], [32, 45], [34, 48],
                      [70, 48], [35, 51], [36, 54]], float)
        design = np.column_stack((np.ones(len(t)), t))
        coef = np.linalg.solve(design.T @ design, design.T @ y)
        residual = np.linalg.norm(y-design@coef, axis=1)
        scale = np.minimum(1., 1.8*np.median(residual)/residual)
        weight = np.diag(scale**2)
        expected = np.linalg.solve(design.T@weight@design, design.T@weight@y)[0]
        self.assertGreater(abs(expected[1]-coef[0, 1]), .01)
        track = Track(1)
        for stamp, pixel in zip(np.r_[-7/30, t], np.vstack(([800, 700], y)), strict=True):
            track.push(stamp, Box(np.array([90., 90.]), pixel, 100., 25.,
                                 np.ones(5)/5, np.zeros(3)))
        obs = describe(track, MockLens(), shape_only=True)
        self.assertIsNone(obs['model'])
        np.testing.assert_allclose(obs['anchor_px'], expected, atol=1e-9, rtol=0.)

    def test_prefix_slots_without_type_calls(self):
        samples = {i: [dict(track=3, model=None)] for i in range(45, 61)}
        self.assertEqual(select(samples).count, 15)
        self.assertEqual(select(samples).track, 3)
        del samples[45]
        self.assertEqual(select(samples).status, 'short')
        samples[45] = [dict(track=3)]
        for i in range(15):
            samples[i] = [dict(track=4, model='other')]
        self.assertEqual(select(samples).status, 'ambiguous')

    def test_strip_types_preserves_geometry_and_slot_boundaries(self):
        row = dict(track=1, model='unverified', anchor_px=[0., 1.], center_px=[1., 2.],
                   width_px=12., height_px=4.)
        frames = [(i, [row]) for i in range(45, 61)]
        self.assertEqual(dict(count(frames)), dict(recordings=1, common=16, shared=16,
                                                   common_locks=1, common_points=1))
        self.assertEqual(row['model'], 'unverified')
        with self.assertRaisesRegex(ValueError, 'invalid slot'):
            count(frames+[(480, [])])
        with self.assertRaisesRegex(ValueError, 'duplicate locked'):
            count(frames+[(61, [row, row])])
