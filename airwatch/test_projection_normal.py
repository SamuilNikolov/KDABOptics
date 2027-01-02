"""Public checks on coverage, paired changes and error summaries at the first warning."""
from pathlib import Path
import math
import unittest

from .projection_normal import (BINS, ESTIMATORS, SUMMARY, TABLE, band, bounds, omissions, rates,
                                read, summarize, verify)


def table(*cells):
    return '| '+' | '.join(str(v) for v in cells)+' |'


class NormalFrequencies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.summary = read(TABLE), read(SUMMARY)
        cls.totals, cls.groups = summarize(cls.rows)
        cls.stats = verify(cls.summary, cls.totals)
        cls.doc = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_NORMAL.md').read_text(encoding='utf8')

    def test_paired_results(self):
        self.assertEqual(len(self.rows), 252)
        self.assertEqual(len(self.groups), 9)
        self.assertEqual(sum(c['scheduled'] for c in self.totals.values()), 21120)
        self.assertTrue(all(r['scalar'] == r['vector'] for r in self.rows))
        for arm, warned, within in [('control', 602, 483), ('forward', 1098, 966),
                                    ('right', 3839, 3574), ('left', 3839, 3574)]:
            c = self.totals[arm]
            self.assertEqual([c[k] for k in ('scheduled', 'unusable', 'warn')], [5280, 1441, warned])
            self.assertEqual((c['paired', True, False], c['paired', False, True]), (0, 0))
            self.assertEqual(c['paired', True, True], within)
            for method in ESTIMATORS:
                self.assertEqual(c[method, 'available'], warned)
                self.assertEqual(c[method, 'within'], within)
                self.assertEqual(sum(c[method, k] for k in BINS), warned)
                self.assertEqual(c[method, 4], 96)
                self.assertEqual(c[method, -4], 0)
                self.assertEqual(self.groups[1][arm][method, 4], 96)
            if arm in ('control', 'right'):
                self.assertIn(f"{9600/warned:.2f}%", self.doc)
        self.assertEqual([self.totals['right'][t] for t in ('6','10','14')], [3768, 71, 0])

    def test_public_summary(self):
        for arm, c in self.totals.items():
            label = 'None' if arm == 'control' else arm.title()
            for method in ESTIMATORS:
                stats = self.stats[arm, method]
                vals = [f"{stats[k]:.2f}".replace('-', '−') for k in
                        ('median_abs_target_m','median_error_m','median_abs_error_m','p90_abs_error_m')]
                self.assertIn(table(label, f"{c['warn']:,}", *vals), self.doc)
                omit = omissions(self.totals, self.groups, arm, method)
                self.assertEqual(len(omit), 9)
                self.assertIn(table(label, f"{c['quiet']:,}", f"{c[method,'within']:,}",
                                    *(f"{v:.2f}" for v in rates(c, method)),
                                    f"{min(omit):.2f}–{max(omit):.2f}"), self.doc)
        self.assertIn(f"{min(v['minimum_ratio'] for v in self.stats.values()):.6f}", self.doc)
        self.assertLess(self.stats['forward','scalar']['median_abs_target_m'], 5.)

    def test_signed_edges_and_interpolation(self):
        self.assertEqual(band(0.), 0)
        for k, x in enumerate((5., 10., 25.), 1):
            for side in (-1, 1):
                self.assertEqual(band(side*x), side*k)
                self.assertEqual(band(side*math.nextafter(x, math.inf)), side*(k+1))
        for v in (math.inf, -math.inf, math.nan):
            with self.assertRaises(ValueError):
                band(v)
        self.assertEqual(bounds({-2: 1, 1: 1}, .5), (-5., 0.))
        self.assertEqual(bounds({1: 1, 4: 1}, 0.), (0., 5.))
        self.assertEqual(bounds({1: 1, 4: 1}, 1.), (25., math.inf))
        self.assertEqual(rates({'warn': 0, 'scheduled': 0}, 'scalar'), [None, None])

    def test_corruption(self):
        for rows in (self.rows[:-1], self.rows+self.rows[:1],
                     [dict(self.rows[0], row='0'), *self.rows[1:]],
                     [dict(self.rows[0], scalar='-5'), *self.rows[1:]]):
            with self.assertRaises(ValueError):
                summarize(rows)
        for change in (dict(available='601'), dict(p90_abs_error_m=24.), dict(median_abs_target_m=5.),
                       dict(median_error_m='nan'), dict(minimum_ratio=1.5)):
            with self.assertRaises(ValueError):
                verify([dict(self.summary[0], **change), *self.summary[1:]], self.totals)


if __name__ == '__main__':
    unittest.main()
