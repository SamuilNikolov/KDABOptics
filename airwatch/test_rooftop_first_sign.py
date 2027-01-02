"""Hand-solvable camera and displacement examples. No aircraft observations are required."""
from fractions import Fraction as Q
import unittest

from .rooftop_first_sign import estimate, horizontal_normal, outcome, rank_two
from .rooftop_projection import camera, displacement


def view(axes=None):
    return camera(dict(center_enu_m=[10, 20, 30], principal_px=[1100, 1100], width=2201, height=2201,
                       axes_enu=axes or [[1, 0, 0], [0, 0, -1], [0, 1, 0]]), {'focal_px': 1000})


class FirstSignGeometry(unittest.TestCase):
    def test_unit_normals_not_pixel_weighting(self):
        # In camera-relative coordinates the equations are E = 3, E-N = 6, E+N = 2.
        # The latter two have squared normal length two before normalization.
        data = [((1100, 1100), (13, 120)), ((2100, 1100), (116, 120)),
                ((100, 1100), (-88, 120))]
        self.assertEqual(estimate(view(), data), (None, (Q(7, 2), -2)))
        self.assertEqual(estimate(view(), data[::-1]), estimate(view(), data))

    def test_inverse_axes_and_constant_shift(self):
        for axes, points in [
                (None, [(11, 120, 35), (8, 320, 30)]),
                ([[0, -1, 0], [0, 0, -1], [1, 0, 0]], [(110, 22, 38), (310, 19, 30)]),
                ([[.8, 0, .6], [.6, 0, -.8], [0, 1, 0]], [(9, 120, 40), (12, 320, 24)]),
                ([[1, 1e-9, 0], [0, 0, -1], [0, 1, 0]], [(11, 120, 40), (8, 320, 34)])]:
            cam = view(axes)
            for dx, dy in [(25, 0), (0, -25), (-7, 3)]:
                pairs = [(cam.project(p), (p[0]+dx, p[1]+dy)) for p in points]
                self.assertEqual(estimate(cam, pairs), (None, (dx, dy)))

    def test_vertical_and_parallel(self):
        up = view([[1, 0, 0], [0, 1, 0], [0, 0, 1]])
        data = [((1100, 1100), (10, 20)), ((1500, 1100), (12, 20)), ((1100, 1300), (10, 21))]
        self.assertEqual(horizontal_normal(up, data[0][0]), (0, 0))
        self.assertEqual(estimate(up, data), ('vertical', None))
        self.assertEqual(estimate(up, data[1:]), (None, (0, 0)))
        same = [((1100, 500), (10, 100)), ((1100, 800), (18, 220))]
        self.assertEqual(estimate(view(), same), ('rank_deficient', None))
        for reason in ('vertical', 'rank_deficient'):
            self.assertEqual(outcome((reason, None), [(0, 25)]*2), reason)

    def test_exact_singular_value_boundary(self):
        for n in range(2, 13):
            ratio = Q(n, 2**52)**2
            for k in (Q(1, 2), 1, 2):
                r = k*ratio
                self.assertEqual(rank_two(n*n*r/(1+r)**2, n), k > 1)
        # Symmetric slopes give a diagonal normal matrix and a known singular value ratio.
        for k in (Q(1, 2), 1, 2):
            d = k*Q(2, 2**52)
            samples = [((1100+1000*s, 1100), (35+100*s, 120)) for s in (-d, d)]
            self.assertEqual(estimate(view(), samples), (None, (25, 0)) if k > 1 else ('rank_deficient', None))

    def test_sign_with_original_error(self):
        base = [((1100, 1100), (-20, 120)), ((2100, 1100), (80, 120))]
        shifted = [(uv, (e+25, n)) for uv, (e, n) in base]
        self.assertEqual(estimate(view(), base), (None, (-30, 0)))
        fit = estimate(view(), shifted)
        self.assertEqual(fit, (None, (-5, 0)))
        east = displacement((1, 0), 'forward')
        self.assertEqual(outcome(fit, [east]*2), 'fixed_nonpositive')
        self.assertEqual(outcome((None, (0, 3)), [east]*2), 'fixed_nonpositive')
        self.assertEqual(outcome((None, (Q(1, 10**30), 0)), [east]*2), 'fixed_positive')

    def test_changing_direction_is_separate(self):
        east, south = [displacement((1, 0), a) for a in ('forward', 'right')]
        self.assertEqual((east, south), ((25, 0), (0, -25)))
        for value, key in [((1, -2), 'all_positive'), ((-1, 0), 'none_positive'),
                           ((1, 0), 'mixed'), ((-1, -2), 'mixed')]:
            self.assertEqual(outcome((None, value), [east, south]), 'varying_'+key)

    def test_invalid_inputs(self):
        for bad in [[], [((0, 0), (0, 0))], [((0, 0), (1, 1))]*13,
                    [((-1, 100), (2, 3))]*2, [((1100, 1100), (0.25, 1))]*2]:
            with self.assertRaises(ValueError):
                estimate(view(), bad)
        with self.assertRaises(ValueError):
            outcome((None, (1, 2)), [(0, 0)]*2)
        with self.assertRaises(ValueError):
            displacement((1, 1), 'forward')
        with self.assertRaises(ValueError):
            displacement((1, 0), 'left')
