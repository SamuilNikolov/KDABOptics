"""Constructed cases for the lateral reversal replay, with no private inputs."""
import unittest

import numpy as np

from .projection_vector_reversal_study import evaluate, paired


class LateralFits(unittest.TestCase):
    def setUp(self):
        self.b = np.tile([[.8, .6], [.8, -.6]], (1, 6, 1))
        self.z = np.zeros((1, 12))
        self.shift = np.full((1, 3, 2), [0., 25.])

    def trial(self, original='QQQ', pos='WWW', neg='WWW'):
        z = [self.z-self.b[..., 0]*v for v in (0, 25, -25)]
        counts = evaluate(self.b, z, np.isfinite(self.z), ([original], [pos], [neg]), self.shift)
        self.assertEqual(sum(counts.values()), 1)
        return next(iter(counts))

    def test_boundary_and_rank(self):
        x = np.array([[-26., 0.], [-25., 0.], [0., 0.], [25., 0.], [26., 0.], [np.nan, np.nan]])
        u = np.tile([1., 0.], (len(x), 1))
        h = u*25
        self.assertEqual(''.join(paired([x, x+h, x-h], u, h)), 'LLBRRU')
        with self.assertRaises(ValueError):
            paired([x, x+h, x-h], u, -h)
        self.b[0, :4] = [.8, .6]
        self.assertEqual(self.trial(), ('full', 0, '6', 'U', 'UBB'))

    def test_independence_of_later_reports(self):
        self.assertEqual(self.trial(), ('full', 0, '6', 'B', 'BBB'))
        self.z[:, 4:] = -100.
        self.assertEqual(self.trial(), ('full', 0, '6', 'B', 'BRR'))
        self.z[:, 8:] = 100.
        self.assertEqual(self.trial(), ('full', 0, '6', 'B', 'BRB'))

    def test_missing_and_isolated_pair(self):
        self.z[:, 1:4] = np.nan
        self.assertEqual(self.trial('SQQ', 'SWW', 'SWW'), ('partial', 0, '10', 'B', 'B'))
        self.z[:, 0] = 500.
        self.assertEqual(self.trial('SQQ', 'SWW', 'SWW')[-1], 'L')
        self.z[:] = np.nan
        self.assertEqual(self.trial('XXX', 'XXX', 'XXX'), ('empty', 0, 'unusable', '-', '-'))

    def test_unmatched_and_malformed(self):
        for signs in (('QWW', 'WWW'), ('QQQ', 'QQQ'), ('SWW', 'SWW')):
            with self.assertRaises(ValueError):
                self.trial('QQQ', *signs)
        self.shift[0, 1] = [25., 0.]
        with self.assertRaises(AssertionError):
            self.trial()


if __name__ == '__main__':
    unittest.main()
