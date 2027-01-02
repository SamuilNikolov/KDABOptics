"""Independent mask, conditional mean and angular checks on the analytical study."""
from math import fsum, hypot
import unittest

import numpy as np

from .projection_frame_support import METRICS
from .test_view_localization import dual
from .view_gaps import TABLE
from .view_gaps_study import calculate, geo, rescore, scores, site_counts


class Identity:
    """Pass through the first two coordinates at unit scale for constructed tests."""
    model = 1
    f = 1000.

    @staticmethod
    def project(p):
        return p[..., :2], np.ones(p.shape[:-1], dtype=bool)


def example(shift, received=None):
    """Repeat the same four-slot example on each block."""
    n = len(shift)
    reports = np.zeros((2, n, 12, 3))
    reports[1, ..., 0] = np.tile(shift, (1, 3))
    kept = np.ones((n, 12), dtype=bool) if received is None else np.tile(received, (1, 3)).astype(bool)
    return Identity(), reports, np.zeros((n, 12, 2)), kept


class SharedGaps(unittest.TestCase):
    def test_incompatible_omissions(self):
        # The two times 0 and 1 are indispensable to different histories.
        args = example([[8, 4, 4, 4], [4, 8, 4, 4]])
        initial = site_counts(*args)
        self.assertEqual(initial[0, 0]['new_lo'], 6)
        self.assertEqual(initial[0, 1]['new_lo'], 3)
        self.assertEqual(initial[0, 2]['new_lo'], 0)
        changes = []
        for mask in (1, 2):
            rows = scores(*rescore(*args, (mask, 0, 0)))
            changes.append(rows[:, 0, 0, 4])
        self.assertEqual(np.array(changes).tolist(), [[False, True], [True, False]])
        self.assertFalse(np.min(changes, axis=0).any())

    def test_gaps_can_add_remove_or_preclude_a_warning(self):
        args = example([[0, 6, 6, 6], [8, 4, 4, 4], [5, 5, 8, 8], [9, 5, 5, 5]],
                       [[1]*4, [1]*4, [1, 1, 0, 0], [0, 1, 1, 1]])
        original = scores(*rescore(*args, (0, 0, 0)))
        delta, used = rescore(*args, (1, 0, 3))
        changed = scores(delta, used)
        self.assertEqual(original[:, 0, 0, 4].tolist(), [False, True, True, True])
        self.assertEqual(changed[:, 0, 0, 4].tolist(), [True, False, False, True])
        self.assertEqual(used[:, 0].tolist(), [14, 14, 2, 14])
        self.assertFalse(changed[2, 0].any())
        np.testing.assert_equal(changed[:, 1], original[:, 1])
        np.testing.assert_equal(changed[3, 0], original[3, 0])
        for bad in ((15, 0, 0), (0, 1), (-1, 0, 0), (True, 1, 0)):
            with self.assertRaises(ValueError):
                rescore(*args, bad)

    def test_all_histories_and_masks(self):
        visited = supported = 0

        def verify(lens, reports, image, received, mask, delta, indices, decisions):
            nonlocal visited, supported
            uv, visible = lens.project(reports)
            self.assertTrue(visible[:, received].all())
            # Select surviving indices directly. Sum signed residuals before testing
            # their length and obtain feasibility via the shifted warning circle.
            raw = (uv-image).tolist()
            independent = np.zeros_like(decisions)
            for i, kept in enumerate(received.tolist()):
                for j in range(3):
                    visited += 1
                    slots = [slot for slot in range(4) if not (mask >> slot & 1) and kept[4*j+slot]]
                    self.assertEqual(indices[i, j], sum(2**slot for slot in slots))
                    if len(slots) < 2:
                        self.assertTrue(np.isnan(delta[:, i, j]).all())
                        continue
                    supported += 1
                    x, y = [tuple(fsum(series[i][4*j+a][b] for a in slots)*1000/(lens.f*len(slots))
                                  for b in (0, 1)) for series in raw]
                    if any(abs(u-v) > 1e-10 for k, point in enumerate((x, y))
                           for u, v in zip(delta[k, i, j], point)):
                        self.fail('mean differs from directly selected residuals')
                    a, b = hypot(*x), hypot(*y)
                    independent[i, j, 0] = True, True, a >= 5, a >= 5, a < 5 <= b, a < 5 <= b
                    independent[i, j, 1] = True, True, a >= 6, a >= 4, a < 4 and b >= 6, dual(x, y, 1)
            np.testing.assert_equal(decisions, independent)

        rows = calculate(verify)
        self.assertEqual(visited, 2880*2*2*11)
        # With 2, 3 or 4 delivered packets, respectively 4, 8 or 11 of the
        # masks retain two or more. Each schedule appears at both ages and sites.
        n = np.concatenate([geo.noise(geo.SEED_OFFSET+i).retained.reshape(-1, 4).sum(axis=1)
                            for i in range(10)])
        self.assertEqual(np.bincount(n).tolist(), [1, 36, 292, 1050, 1501])
        self.assertEqual(supported, 2*2*(292*4+1050*8+1501*11))
        self.assertEqual(len(rows), 240)
        geo.check(METRICS, {TABLE+'.csv': rows})


if __name__ == '__main__':
    unittest.main()
