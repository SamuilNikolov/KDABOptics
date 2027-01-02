"""Check both gain matrices with constructed data and explicit time gaps."""
from collections import Counter, defaultdict
import unittest

import numpy as np

from .projection_vector_component_study import estimate, gains, visit


class Gains(unittest.TestCase):
    def setUp(self):
        angles = np.linspace(.1, .6, 12)
        self.rays = np.stack((np.sin(angles), np.cos(angles)), axis=1)[None]
        self.mask = np.ones((1, 12), dtype=bool)

    def test_external_axis_and_translation(self):
        self.mask[:, [1, 2, 4, 8]] = False
        a = self.rays[..., ::-1]*[1., -1.]
        used = self.mask[0]
        ids = np.flatnonzero(used)
        mat = a[0, used]
        k = 9*(.59049**np.abs(np.subtract.outer(ids, ids)))*(mat @ mat.T)
        normal = mat.T @ np.linalg.inv(k)
        both = gains(self.rays, self.mask)
        o, g = (item[0][0][:, used] for item in both)
        np.testing.assert_allclose(o, np.linalg.solve(mat.T @ mat, mat.T))
        np.testing.assert_allclose(g, np.linalg.solve(normal @ mat, normal))
        np.testing.assert_allclose(both[1][1][0], np.linalg.inv(normal @ mat))
        self.assertTrue((np.linalg.eigvalsh(both[0][1]-both[1][1]) >= -1e-10).all())
        for gain, _ in both:
            for delta in ([25., 0.], [0., -25.], [1., 7.]):
                z = np.where(self.mask, a @ delta, np.nan)
                np.testing.assert_allclose(estimate(gain, z, self.mask)[0], delta, atol=1e-10)
            with self.assertRaises(ValueError):
                estimate(gain, np.zeros(self.mask.shape), self.mask)

    def test_rank_and_missing_rows(self):
        self.mask[:, 1:] = False
        with self.assertRaises(ValueError):
            gains(self.rays, self.mask)
        self.mask[:, 11] = True
        self.rays[~self.mask] = np.nan
        a, b = gains(self.rays, self.mask)
        np.testing.assert_allclose(a[0], b[0], atol=1e-10)
        np.testing.assert_allclose(a[1], b[1], atol=1e-10)
        self.rays[:, 11] = self.rays[:, 0]
        with self.assertRaises(ValueError):
            gains(self.rays, self.mask)

    def cell(self, codes):
        values = [np.where(self.mask, x*self.rays[..., 1], np.nan) for x in (0., 25., -25.)]
        h = np.tile([25., 0.], (1, 3, 1))
        block, widths = defaultdict(Counter), defaultdict(list)
        visit((self.rays, values, self.mask, tuple([s] for s in codes), h), block, widths)
        return block

    def test_freshness_and_trigger(self):
        self.mask[:, -3:] = False
        block = self.cell(('WQS', 'WWS', 'WQS'))
        self.assertEqual(len(block), 4)
        for (flag, _, _), c in block.items():
            self.assertEqual((flag, c['point'], c['same_point'], c['both']), (1, 1, 1, 1))
        self.mask[:, -4:] = False
        self.assertEqual(self.cell(('WQX', 'WWX', 'WQX')), {})
        self.mask[:, :4] = False
        self.mask[:, -4:] = True
        self.assertEqual(self.cell(('XQQ', 'XWW', 'XWQ')), {})


if __name__ == '__main__':
    unittest.main()
