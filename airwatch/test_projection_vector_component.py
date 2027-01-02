"""Test the component analysis on fixed designs and on exact boundaries."""
from math import exp, isclose
from pathlib import Path
from statistics import NormalDist
import unittest

from .projection_vector_component import (MULTIPLIER, REGIONS, TABLE, WIDTHS, band, lines,
                                         omitted, peak_range, probability, read, summarize)


class FixedDesign(unittest.TestCase):
    def test_multipliers(self):
        ellipse, component = MULTIPLIER['ellipse'], MULTIPLIER['component']
        self.assertAlmostEqual(1-exp(-ellipse**2/2), .95)
        self.assertAlmostEqual(2*NormalDist().cdf(component)-1, .95)
        self.assertAlmostEqual(component, 1.959963984540054)
        self.assertGreater(ellipse, component)
        self.assertGreater(2*NormalDist().cdf(ellipse)-1, .98)

    def test_nested_regions(self):
        for sd in (.01, 1., 9., 11., 13., 100.):
            for e in range(-65, 66):
                a, w = band(e, sd, 'ellipse')
                b, v = band(e, sd, 'component')
                self.assertEqual(a.point, b.point)
                self.assertLess(v, w)
                self.assertLessEqual(a.missed, b.missed)
                for x, y in ((a.right, b.right), (a.left, b.left)):
                    if x != 'Z':
                        self.assertEqual(x, y)
        self.assertTrue(band(0, 11., 'ellipse')[0].wide)
        self.assertFalse(band(0, 11., 'component')[0].wide)

    def test_probability_uses_one_shared_error(self):
        for rule in REGIONS:
            c = MULTIPLIER[rule]
            self.assertAlmostEqual(probability(25/c, rule), 0.)
            self.assertEqual(probability(30/c, rule), 0.)
            for sd in (2., 6., 10., 11., 20., 100.):
                x = 25-c*sd
                ref = NormalDist(0, sd)
                p = probability(sd, rule)
                self.assertTrue(isclose(p, max(0., ref.cdf(x)-ref.cdf(-x)), abs_tol=1e-14))
                low, high = peak_range(round(c*sd, 3), rule)
                self.assertLessEqual(low, p)
                self.assertLessEqual(p, high)

    def test_invalid(self):
        for x in (0., -1., float('nan'), float('inf')):
            for fn in (peak_range, probability):
                with self.assertRaises(ValueError):
                    fn(x, 'component')
            with self.assertRaises(ValueError):
                band(0, x, 'ellipse')
        for fn in (peak_range, probability):
            with self.assertRaises(ValueError):
                fn(10., 'selected')
        with self.assertRaises(ValueError):
            peak_range(.0004, 'ellipse')


class PublicComponents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.widths = read(TABLE), read(WIDTHS)
        cls.data = summarize(cls.rows, cls.widths)
        cls.doc = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_COMPONENT.md').read_text(
            encoding='utf8')

    def test_tables(self):
        rows = [r for r in self.doc.splitlines() if r.startswith('| ') and
                r.split('|')[1].strip() not in ('Fit', 'Region', 'Passage')]
        self.assertEqual(rows, list(lines(self.data)))
        self.assertEqual((len(self.rows), len(self.widths)), (72, 4))
        pooled, controls, groups, schedule, widths = self.data
        self.assertEqual(sum(schedule), 5280)
        for k, c in pooled.items():
            self.assertEqual((c['n'], controls[k]['n']), (3657, 566))
            self.assertEqual(sum(g[k]['n'] for g in groups), c['n'])
            if k[1] == 'ellipse':
                self.assertGreater(widths[k][0], 25)
                self.assertEqual((c['wide'], c['both']), (3657, 0))
            else:
                self.assertEqual([i for i, g in enumerate(groups, 1) if g[k]['both']], [1, 7, 8])
                low, high = omitted(groups, k)
                self.assertIn(f'{100*low:.2f}% to {100*high:.2f}%', self.doc)
        for key in ('ordinary', 'generalized'):
            a = pooled[key, 'component']
            self.assertIn(f"{100*a['point']/a['n']:.2f}%", self.doc)
            self.assertIn(f"{a['both']} of {a['n']:,}", self.doc)

    def test_paired_transitions(self):
        pooled, controls = self.data[:2]
        a, b = [pooled[m, 'component'] for m in ('ordinary', 'generalized')]
        self.assertEqual((a['point'], b['point'], a['same_point']), (3208, 3254, 3146))
        self.assertEqual((a['both'], b['both'], a['same_both']), (49, 110, 34))
        u = controls['generalized', 'component']
        self.assertEqual((b['miss'], u['miss'], b['miss']-u['miss']), (266, 112, 154))
        self.assertIn(f"{b['miss']} updates ({100*b['miss']/b['n']:.2f}%)", self.doc)
        self.assertIn(f"{u['miss']} misses among {u['n']} updates with a control warning and "
                      f"{b['miss']-u['miss']} among the remaining {b['n']-u['n']:,} updates", self.doc)
        mass = 2*NormalDist().cdf(MULTIPLIER['ellipse'])-1
        self.assertIn(f'probability {100*mass:.2f}%', self.doc)

    def test_impossible_or_missing_evidence(self):
        for bad in (self.rows[:-1], self.rows*2):
            with self.assertRaises(ValueError):
                summarize(bad, self.widths)
        for field in ('row', 'control_warn', 'point', 'same_point', 'same_both', 'both',
                      'miss', 'n', 'wide', 'point_wide', 'rp', 'fit', 'region'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                summarize([dict(self.rows[0], **{field: '125'}), *self.rows[1:]], self.widths)
        for idx, field, value in [(0, 'minimum_m', '27.999'), (2, 'n', '3656'),
                                  (3, 'minimum_m', 'nan'), (1, 'median_m', '28.981')]:
            w = [dict(x) for x in self.widths]
            w[idx][field] = value
            with self.assertRaises(ValueError):
                summarize(self.rows, w)
        with self.assertRaises(ValueError):
            summarize(self.rows, self.widths[:-1])


if __name__ == '__main__':
    unittest.main()
