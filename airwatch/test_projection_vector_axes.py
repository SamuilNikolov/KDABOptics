"""Verify the paired changes, denominators and projected intervals in the public report."""
from pathlib import Path
import unittest

from .projection_vector_axes import POINTS, TABLE, omissions, read, summarize


DOC = Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_AXES.md'


class ProjectionAxes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read(TABLE)
        cls.totals, cls.groups = summarize(cls.rows)
        cls.doc = DOC.read_text(encoding='utf8')

    def test_denominators(self):
        self.assertEqual(len(self.rows), 162)
        self.assertEqual(len(self.groups), 9)
        for arm in ('right', 'left'):
            c = self.totals[arm]
            self.assertEqual([c[k] for k in ('scheduled', 'unusable', 'quiet', 'warn', 'unavailable')],
                             [5280, 1441, 0, 3839, 0])
            self.assertEqual((c['6'], c['10'], c['14']), (3768, 71, 0))
            self.assertIn(f"{c['warn']:,} of {c['scheduled']:,} replays", self.doc)
            self.assertIn(f"at 6 s in {c['6']:,} replays and at 10 s in {c['10']}", self.doc)
        c = self.totals['control']
        self.assertEqual((c['warn'], c['quiet'], c['unusable'], c['out']), (602, 3237, 1441, 152))
        out = c['warn']-c['normal_interval', 'Z']
        self.assertEqual((out, c['normal_interval', 'P'], c['normal_interval', 'N']), (123, 104, 19))
        for name in ('warn', 'scheduled'):
            self.assertIn(f"{out} of {c[name]:,}", self.doc)
            self.assertIn(f"({100*out/c[name]:.2f}%)", self.doc)

    def test_reversals(self):
        right, left = self.totals['right'], self.totals['left']
        self.assertEqual([right[k, 'P'] for k in POINTS], [3839, 3839, 3839, 2401])
        self.assertEqual([left[k, 'P'] for k in POINTS], [3743, 3743, 3743, 2707])
        for k, label in zip(POINTS, ('Mean signed distance in the warning window',
                                    'Mean signed distance through the warning',
                                    'Fitted component across the mean camera bearing',
                                    'Same fitted vector projected onto the imposed shift'), strict=True):
            self.assertIn(f"| {label} | {right[k, 'P']:,} | {left[k, 'P']:,} |", self.doc)
        for arm, lost, gained in (('right', 1438, 0), ('left', 1132, 96)):
            c = self.totals[arm]
            self.assertTrue(all(c[k, 'Z'] == 0 for k in POINTS))
            self.assertTrue(all(c[a, k] == 0 for k in ('prefix', 'normal') for a in ('lost', 'gained')))
            self.assertEqual((c['lost', 'course'], c['gained', 'course']), (lost, gained))
            self.assertEqual(c['normal', 'P']-lost+gained, c['course', 'P'])
            self.assertIn(f"reversed {lost:,} correct signs ({100*lost/c['warn']:.2f}%", self.doc)
            rates = omissions(self.totals, self.groups, arm)
            self.assertIn(f"{min(rates):.2f}% to {max(rates):.2f}%", self.doc)

    def test_interval_partition(self):
        for arm, counts in (('right', ((3839, 0, 0), (110, 3630, 99))),
                            ('left', ((3743, 1, 95), (169, 3657, 13)))):
            c = self.totals[arm]
            for label, key, expected in zip(('bearing', 'course'), ('normal', 'course'), counts, strict=True):
                values = tuple(c[key+'_interval', v] for v in 'PZN')
                self.assertEqual(values, expected)
                self.assertEqual(sum(values), c['warn'])
                text = ' | '.join(f'{v:,}' for v in values)
                self.assertIn(f"| {arm.title()}ward, across {label} | {text} |", self.doc)

    def test_reject_inconsistent_cells(self):
        i = next(i for i, r in enumerate(self.rows)
                 if r['stream'] == 'right' and r['first'] == '6' and r['course_interval'] == 'N')
        for change in (dict(prefix='N'), dict(origin='in'), dict(row='10'), dict(course='P'),
                       dict(normal='N'), dict(encounters='0'), dict(first='quiet')):
            rows = self.rows.copy()
            rows[i] = dict(rows[i], **change)
            with self.assertRaises(ValueError):
                summarize(rows)
        with self.assertRaises(ValueError):
            summarize(self.rows+self.rows[:1])


if __name__ == '__main__':
    unittest.main()
