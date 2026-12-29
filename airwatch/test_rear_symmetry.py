import unittest
import numpy as np

from .rear_symmetry import features, select


class RearSymmetry(unittest.TestCase):
    def test_darker_cores_and_single_horizon(self):
        gray = np.full((130, 180), 200, 'u1')
        gray[:60] = 120
        coords = np.array([[60, 60, 120, 60]])
        self.assertAlmostEqual(features(gray, coords)[0, 0], 0.)
        y, x = np.ogrid[:130, :180]
        for cx in (60, 120):
            gray[(y-60)**2+(x-cx)**2 < 25] = 5
        score = features(gray, coords)[0]
        self.assertGreater(score[0], .99)
        self.assertGreater(score[2], .8)

    def test_pair_geometry(self):
        gray = np.full((100, 140), 100, 'u1')
        with self.assertRaises(ValueError):
            features(gray, np.asarray([[100, 10, 10, 10]]))

    def test_top_k_and_stable_tie(self):
        scores = np.full(6, .4)
        cues = np.zeros((6, 3))
        cues[4] = 1.
        self.assertEqual(select(scores, cues, 'four'), 1)
        self.assertEqual(select(scores, cues, 'mixed'), 5)
        self.assertEqual(select(scores, cues, 'original'), 1)
