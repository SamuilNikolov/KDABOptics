"""Independent arithmetic checks of common-angle persistence with constructed rays."""
from copy import deepcopy
from fractions import Fraction
import math
import unittest

from . import projection_course_interval as study


class CourseIntervals(unittest.TestCase):
    def setUp(self):
        camera = dict(enu=[10, 0, 0], right=[1, 0, 0], up=[0, 0, 1], forward=[0, 1, 0],
                      height=600, fit=1, projection=1, f_px=1000, cx=500, cy=500)
        self.model = study.calibration(dict(edge=1000, cameras={'cam0': camera}))
        self.sensor = self.model[0]

    def test_exact_input_and_endpoint_enclosures(self):
        for value in (0, -13.1, 1e-20, 1.235875):
            self.assertEqual(Fraction(study.exact(value), study.SCALE), Fraction(value))
        with self.assertRaises(ValueError):
            study.exact(2.**-200)
        for angle in range(11):
            a, b = study.endpoints(angle)
            self.assertLessEqual(b-a, 1)
            value = math.tan(math.radians(angle)/2)
            self.assertLessEqual(a/study.GRID, value)
            self.assertGreaterEqual(b/study.GRID, value)
        with self.assertRaises(ValueError):
            study.endpoints(11)

    def test_positive_depth_and_fixed_height(self):
        self.assertEqual(self.sensor.cy, study.exact(300))
        for arm, direction in [('forward', 0), ('right', 90)]:
            data, _ = study.ray(self.model, (40, 1000, 30), (0, 1), (500, 300), arm)
            for m in (-8, -3, 0, 3, 8):
                t = m*study.GRID//100
                u, v, z = study.vertex(data, t, t)
                theta = 2*math.atan(t/study.GRID)+math.radians(direction)
                depth = 1000+25*math.cos(theta)
                self.assertAlmostEqual(u/(z*study.SCALE), 500+1000*(30+25*math.sin(theta))/depth)
                self.assertAlmostEqual(v/(z*study.SCALE), 300-30000/depth)
                self.assertTrue(self.sensor.inside(u, v, z))

    def test_control_polygon_encloses_perspective(self):
        coeffs, _ = study.ray(self.model, (45, 600, 40), (.6, .8), (600, 230), 'forward')
        left, right = -study.GRID//13, study.GRID//20
        ctrl = [study.vertex(coeffs, a, b) for a, b in ((left, left), (left, right), (right, right))]
        for i in range(31):
            t = Fraction(i, 30)
            position = (1-t)*left+t*right
            point = study.vertex(coeffs, position, position)
            for j in range(3):
                self.assertEqual(point[j], (1-t)**2*ctrl[0][j]+2*t*(1-t)*ctrl[1][j]+t*t*ctrl[2][j])
            for j in range(2):
                ratios = [Fraction(c[j], c[2]) for c in ctrl]
                self.assertLessEqual(min(ratios), point[j]/point[2])
                self.assertGreaterEqual(max(ratios), point[j]/point[2])

    def test_inclusive_threshold_and_cancellation(self):
        def fixed(x, y):
            return study.ray(self.model, (10+x, 1000, -y), (0, 1), (500, 300), 'control')
        a = fixed(3, 4)
        self.assertEqual(study.interval(self.sensor, [a]*2, 10), 'W')
        self.assertEqual(study.interval(self.sensor, [fixed(3, 3.999999)]*2, 10), 'Q')
        self.assertEqual(study.interval(self.sensor, [a, fixed(-3, -4)], 10), 'Q')

    def test_interior_dip_with_nine_positive_samples(self):
        # A constructed scalar residual 4 + ((t-.065)/.01)^2 crosses five twice
        # strictly between 5 and 10 degrees. Its depth is constant and positive.
        d = study.GRID
        a, b = 65*d//1000, d//100
        scale = study.SCALE
        ray = (((scale*(504*b*b+a*a), -a*scale, scale), (300*scale*b*b, 0, 0),
                (b*b, 0, 0)), (500*scale, 300*scale))
        rays = [ray, ray]
        self.assertEqual(study.grid(self.sensor, rays), 'W'*9)
        self.assertEqual(study.interval(self.sensor, rays, 5), 'W')
        self.assertEqual(study.interval(self.sensor, rays, 10), 'Q')
        self.assertEqual(study.interval(self.sensor, rays, 10, max_depth=0), '?')
        self.assertEqual(study.interval(self.sensor, rays, 10, budget=1), '?')

    def test_boundary_and_ambiguous_support(self):
        s = study.SCALE
        self.assertTrue(self.sensor.inside(-s//2, 300*s, 1))
        self.assertFalse(self.sensor.inside(999*s+s//2, 300*s, 1))
        self.assertFalse(self.sensor.inside(-s//2, -s//2, 1))
        self.assertFalse(self.sensor.inside(0, 0, 0))
        outside = study.ray(self.model, (509, 1000, 0), (0, 1), (500, 300), 'right')
        self.assertEqual(study.interval(self.sensor, [outside]*2, 10), 'O')
        behind = study.ray(self.model, (10, -100, 0), (0, 1), (500, 300), 'control')
        self.assertEqual(study.interval(self.sensor, [behind]*2, 5), 'O')
        # The middle control point leaves the view but the entire curve stays inside.
        d = study.GRID
        curve = (((990*s*d*d, 0, -2000*s), (300*s*d*d, 0, 0), (d*d, 0, 0)), (0, 0))
        self.assertEqual(study.interval(self.sensor, [curve]*2, 10, max_depth=0), '?')
        self.assertEqual(study.interval(self.sensor, [curve]*2, 10), 'W')

    def test_aggregate_patterns_and_document(self):
        rows = study.read(study.TABLE)
        result = study.summarize(rows)
        doc = (study.ROOT.parent/'PROJECTION_COURSE_INTERVAL.md').read_text(encoding='utf-8')
        table = [line for line in doc.splitlines() if line.startswith('| ')][1:]
        for j, (angle, line) in enumerate(zip(study.SPANS, table, strict=True)):
            r, f = result['right'][angle], result['forward'][angle]
            self.assertEqual(r['W'], r['nominal'])
            self.assertEqual(r['W'], 10346)
            self.assertEqual(f['nominal'], 920)
            self.assertEqual(f['W'], [732, 593, 318, 58][j])
            self.assertEqual(f['interior_quiet'], int(angle == 10))
            self.assertEqual(f['?']+f['O'], 0)
            self.assertEqual([int(x.replace(',', '')) for x in line.strip('|').split('|')],
                             [angle, f['sampled'], f['W'], f['Q'], f['interior_quiet'], r['W']])
        for k, v in [('arm','unknown'), ('windows','0'), ('continuous','WWWW'),
                     ('continuous','QWWW'), ('continuous','XX??'), ('sampled','QQQQQQQQQ')]:
            changed = deepcopy(rows)
            changed[0][k] = v
            with self.assertRaises(ValueError):
                study.summarize(changed)
        for changed in (rows[:-1], rows*2):
            with self.assertRaises(ValueError):
                study.summarize(changed)
