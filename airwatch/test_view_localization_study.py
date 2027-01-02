"""Verify every supported window independently of the integer disk construction."""
from math import hypot
import unittest

from .projection_frame_support import METRICS
from .test_view_localization import dual
from .view_geometry import Pinhole, check
from .view_localization import Window
from .view_localization_study import calculate


class ProjectedImages(unittest.TestCase):
    def test_all_projected_pairs(self):
        self.assertAlmostEqual(Pinhole.f/1000, 4.414003, places=6)
        n = 0

        def verify(x, y, radius, result):
            nonlocal n
            r = float(radius)
            a, b = hypot(*x), hypot(*y)
            self.assertEqual(result, Window(a >= 5, a-r >= 5, a+r >= 5, a < 5 <= b,
                                            a+r < 5 <= b-r, dual(x, y, r), a-r < 5 <= b+r))
            n += 1

        rows = calculate(verify)
        self.assertEqual(n, 2843*2*2*8)
        self.assertEqual(len(rows), 320)
        check(METRICS, {'view_localization.csv': rows})


if __name__ == '__main__':
    unittest.main()
