"""Independent hand calculations of a signed rooftop discrepancy and its reference error."""
from decimal import Decimal as D, localcontext
from fractions import Fraction as Q
from pathlib import Path
from random import Random
import unittest

from .rooftop_distance import estimate, root, signed_band
from .test_rooftop_first_sign import view


NORTH = [((1100, 1100), (35, 100)), ((1100, 800), (35, 120))]


class DistanceTests(unittest.TestCase):
    def measure(self, cam, pairs):
        reason, result = estimate(cam, pairs)
        self.assertIsNone(reason)
        return result

    def test_equal_bearings_and_rotated_frame(self):
        # East is negative for a north-facing camera, regardless of range or elevation.
        a = self.measure(view(), NORTH)
        self.assertEqual(a.distance, (-25, -25))
        self.assertEqual(a.length, (2, 2))
        self.assertEqual(a.effect([(0, 100)]*2), (0, 0))
        east = view([[0, -1, 0], [0, 0, -1], [1, 0, 0]])
        data = [(uv, (10+n-20, 20-e+10)) for uv, (e, n) in NORTH]
        self.assertEqual(self.measure(east, data).distance, a.distance)
        self.assertEqual(a.effect([(25, 0), (-25, 0)]), (0, 0))

    def test_paper_report_epoch_target_and_bound(self):
        paper = Path(__file__).resolve().parents[1]/'paper'
        text = (paper/'sections/discussion.tex').read_text(encoding='utf8')
        methods = (paper/'sections/statistics.tex').read_text(encoding='utf8')
        self.assertIn(r'd_\perp=-\sum_i\mathbf n_i(\mathbf p_{H,i}-\mathbf r_{H,i})/\|\mathbf B\|', methods)
        self.assertIn(r'\sum_i\epsilon_i/\|\mathbf B\|', text)
        self.assertIn('independent positions at the report epochs',
                      (paper/'outline.tex').read_text(encoding='utf8'))
        # Two rays with bearings (+/-3/5, 4/5). Compare with the paper's
        # clockwise normals and report-minus-reference convention directly.
        pairs = [((1850, 1100), (93, 120)), ((350, 1100), (-60, 120))]
        m = self.measure(view(), pairs)
        r = [(85, 121), (-64, 119)]
        target = -Q(4*8-3*(-1)+4*4+3*1, 8)
        self.assertEqual(m.distance, (Q(-13, 2),)*2)
        error = m.distance[0]-target
        self.assertEqual(m.reference_error(r, [0, 0]), (error, error))
        slack = Q(1+2, 1)/Q(8, 5)
        self.assertEqual(m.reference_error(r, [1, 2]), (error-slack, error+slack))

    def test_unequal_ray_scales_and_variable_course(self):
        # Unit normals are (-1,0) and (-4/5,3/5). Length sqrt(18/5).
        pairs = [((1100, 1100), (13, 120)), ((1850, 1100), (90, 120))]
        m = self.measure(view(), pairs)
        self.assertEqual(self.measure(view(), pairs[::-1]).distance, m.distance)
        self.assertEqual(m.length, root(Q(18, 5)))
        lo, hi = m.distance
        self.assertLess(lo, hi)
        self.assertLess(hi, 0)
        self.assertLess(hi**2, Q(245, 18))
        self.assertGreater(lo**2, Q(245, 18))
        self.assertLess(hi-lo, Q(1, 10**27))
        effect = m.effect([(25, 0), (0, 25)])
        self.assertLess(effect[1], 0)
        self.assertLess(effect[1]**2, Q(250, 9))
        self.assertGreater(effect[0]**2, Q(250, 9))

    def test_original_error_is_not_shift_or_reference_error(self):
        # Original reports 30 m west of image rays. Truth is 2 m east of the rays.
        base = [(uv, (-20, n)) for uv, (_, n) in NORTH]
        moved = [(uv, (e+25, n)) for uv, (e, n) in base]
        a, b = [self.measure(view(), observations) for observations in (base, moved)]
        self.assertEqual(a.distance, (30, 30))
        self.assertEqual(b.distance, (5, 5))
        self.assertEqual(b.effect([(25, 0)]*2), (-25, -25))
        reference = [(12, 100), (12, 120)]
        # The moved report lies 7 m west of truth. Estimate minus target is 5-7.
        for m in (a, b):
            self.assertEqual(m.reference_error(reference, [0, 0]), (-2, -2))
            self.assertEqual(m.reference_error(reference, [1, 3]), (-4, 0))

    def test_reference_bound_grows_when_bearings_diverge(self):
        up = view([[1, 0, 0], [0, 1, 0], [0, 0, 1]])
        # Two bearings (3/5,4/5) and (3/5,-4/5). Unit disks give +/-5/3 m.
        positions = [(13, 24), (13, 16)]
        pairs = list(zip([(1400, 1500), (1400, 700)], positions))
        m = self.measure(up, pairs)
        self.assertEqual(m.length, (Q(6, 5),)*2)
        self.assertEqual(m.distance, (0, 0))
        self.assertEqual(m.reference_error(positions, [1, 1]), (Q(-5, 3), Q(5, 3)))
        # Achieve the upper bound by moving along each measured normal.
        shifted = [(13-Q(4, 5), 24+Q(3, 5)), (13+Q(4, 5), 16+Q(3, 5))]
        self.assertEqual(m.reference_error(shifted, [0, 0]), (Q(5, 3),)*2)

    def test_bad_geometry_or_unresolved_axis(self):
        up = view([[1, 0, 0], [0, 1, 0], [0, 0, 1]])
        self.assertEqual(estimate(up, NORTH), ('vertical', None))
        for epsilon in (0, Q(1, 10**40)):
            pairs = [((1300, 1100), (30, 20)), ((900, 1100+epsilon), (-10, 20))]
            self.assertEqual(estimate(up, pairs), ('unresolved_axis', None))

    def test_from_world_coordinates(self):
        # Generate the image from the given ray. Independently compute the
        # expected distance using these world directions, not an inverted camera.
        rng = Random(739)
        cameras = (view([[.8, 0, .6], [.6, 0, -.8], [0, 1, 0]]),
                   view([[1, 0, 0], [0, -.6, -.8], [0, .8, -.6]]))
        with localcontext() as ctx:
            ctx.prec = 80
            for cam in cameras:
                for count in range(2, 13):
                    for _ in range(8):
                        east = north = numerator = D(0)
                        pairs = []
                        for i in range(count):
                            x, y = rng.randint(-600, 600), rng.randint(1500, 5000)
                            pixel = cam.project((10+x, 20+y, 30-rng.randint(0, 200)))
                            dx, dy = rng.randint(-45, 45), rng.randint(-45, 45)
                            pairs.append((pixel, (10+x+dx, 20+y+dy)))
                            length = D(x*x+y*y).sqrt()
                            east += D(x)/length
                            north += D(y)/length
                            numerator += D(x*dy-y*dx)/length
                        expected = Q(numerator/(east*east+north*north).sqrt())
                        lo, hi = self.measure(cam, pairs).distance
                        self.assertLessEqual(lo, expected)
                        self.assertLessEqual(expected, hi)
                        self.assertLess(hi-lo, Q(1, 10**25))

    def test_cut_points_without_rounding(self):
        eps = Q(1, 10**60)
        self.assertEqual(signed_band((0, 0)), 'zero')
        for s, name in ((1, 'positive_'), (-1, 'negative_')):
            for k, x in enumerate((5, 10, 25), 1):
                self.assertEqual(signed_band((s*x,)*2), name+str(k))
                self.assertEqual(signed_band((s*(x+eps),)*2), name+str(k+1))
                self.assertEqual(signed_band((s*x-eps, s*x+eps)), 'boundary')
        self.assertEqual(signed_band((-eps, eps)), 'boundary')

    def test_reject_unscreened_values(self):
        for pairs in ([], NORTH[:1], NORTH*7, [((-1, 0), (0, 0))]*2, [((1, 2), (0.25, 1))]*2):
            with self.assertRaises(ValueError):
                estimate(view(), pairs)
        m = self.measure(view(), NORTH)
        for radii in ([0], [-1, 0], [True, 1], [0., 0]):
            with self.assertRaises(ValueError):
                m.reference_error([(10, 120)]*2, radii)
        with self.assertRaises(ValueError):
            m.effect([(1, 2)])
        with self.assertRaises(ValueError):
            signed_band((1, 0))
