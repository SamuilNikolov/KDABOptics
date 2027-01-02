"""Verify continuous phase boundaries without an optical replay."""
from fractions import Fraction
import unittest

from .projection_frame_phase import cells, HALF_FRAME, RADIUS


class PhaseTest(unittest.TestCase):
    def test_cells(self):
        parts = tuple(cells())
        self.assertEqual(len(parts), 25)
        self.assertEqual(sum(r.width for r in parts), 2*HALF_FRAME)
        self.assertEqual(sum(r.width for r in parts if len(r.test_ticks)>1), 480)
        self.assertEqual(sum(r.width == 0 for r in parts), 13)
        self.assertEqual({r.test_ticks for r in parts if r.start == r.end == 0}, {(-1, 0, 1)})
        # Twice the internal resolution, including every boundary and its two sides.
        # An even tick is an isolated point. An odd tick denotes an open interval.
        for j in range(-2*HALF_FRAME, 2*HALF_FRAME+1):
            t = Fraction(j, 2)
            cell, = [r for r in parts if r.start < t < r.end or r.start == t == r.end]
            def intersects(k, radius):
                if k % 2:
                    return (k-1)*250 < t+radius and (k+1)*250 > t-radius
                return abs(k*250-t) <= radius
            ticks = range(-6, 7)
            self.assertEqual([k for k in ticks if intersects(k, 0)], [cell.nominal_tick])
            self.assertEqual(tuple(k for k in ticks if intersects(k, RADIUS)), cell.test_ticks)
