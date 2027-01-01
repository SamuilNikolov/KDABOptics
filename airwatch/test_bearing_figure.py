"""Verify the diagram and trends without Matplotlib or private observations."""
from math import dist, hypot, radians, sin, cos
from pathlib import Path
import unittest

from .bearing_figure import projection


class BearingFigure(unittest.TestCase):
    def test_perpendicular_and_oriented_distance(self):
        for degree in range(-60, 61):
            for lateral in (-25, 25):
                for age in (0., .1):
                    ray, normal, point, foot, z = projection(degree, lateral, extra_s=age)
                    self.assertAlmostEqual(hypot(*ray), 1.)
                    self.assertAlmostEqual(hypot(*normal), 1.)
                    self.assertAlmostEqual(sum(x*y for x, y in zip(foot, normal)), 0.)
                    self.assertAlmostEqual(dist(foot, point), abs(z))
                    for x, y, n in zip(point, foot, normal):
                        self.assertAlmostEqual(x-y, z*n)
                    self.assertAlmostEqual(z, lateral*cos(radians(degree))-70*age*sin(radians(degree)))

    def test_marked_geometry(self):
        _, _, q, _, z = projection(39, 25)
        self.assertEqual(q, (25., -7.))
        self.assertEqual(round(z, 2), 15.02)
        self.assertEqual(round(projection(39, 25, extra_s=0.)[-1], 2), 19.43)
        self.assertEqual(round(projection(39, -25)[-1], 2), -23.83)
        for i in range(1, 241):
            degrees = i/4
            left = projection(degrees, -25)[-1]
            right = projection(degrees, 25)[-1]
            nominal = projection(degrees, 25, extra_s=0.)[-1]
            self.assertTrue(5 < right < nominal < abs(left) < 28)
            self.assertAlmostEqual(projection(-degrees, -25)[-1], -right)
            self.assertAlmostEqual(projection(-degrees, 25)[-1], -left)

    def test_caption_and_terms(self):
        folder = Path(__file__).resolve().parents[1]/'paper/sections'
        src = (folder/'statistics.tex').read_text(encoding='utf8')
        self.assertIn(r'(d_F-v\delta t)\sin\alpha_i+d_R\cos\alpha_i', src)
        self.assertIn(r'100~ms of report age in level flight at 70~m/s', src)
        self.assertIn(r'25~m rightward shift', src)
        self.assertIn(r'7~m behind the shifted position', src)
        self.assertIn(r'\includegraphics[width=\textwidth]{figures/bearing.pdf}', src)
        self.assertLess(src.index(r'\ref{fig:bearing}'), src.index(r'\label{fig:bearing}'))
