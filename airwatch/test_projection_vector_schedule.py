"""Reconcile scheduled outcomes, first warnings, signs, comparison samples and omissions."""
from collections import Counter
from fractions import Fraction
from pathlib import Path
import unittest

from . import projection_vector_first as prior
from .projection_vector_schedule import GROUPS, ORDER, TABLE, passage_summary, read, split_gaps, summarize


DOC = Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_SCHEDULE.md'


def cells(*values):
    return '| '+' | '.join(f'{v:,}' if isinstance(v, int) else v for v in values)+' |'


class Scheduled(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.groups = read(TABLE), read(GROUPS)
        cls.counts, cls.paired, cls.selected, cls.ranges = summarize(cls.rows, cls.groups)
        cls.doc = DOC.read_text(encoding='utf8')

    def test_schedule(self):
        self.assertEqual(len(self.rows), 141)
        control, f, r = self.counts
        self.assertEqual(control['any_warning'], 602)
        self.assertEqual(control['incomplete_warning'], 128)
        self.assertEqual(sum(int(v['encounters']) for v in self.rows if v['control'] == 'XXX'), 1440)
        self.assertEqual(sum(int(v['encounters']) for v in self.rows if v['control'] == 'SSX'), 1)
        self.assertIn('1,440 had no pair and one had two pairs in different windows', self.doc)
        for label, key in [('No usable window', 'unobserved'),
                           ('At least one usable window, no warning', 'quiet_observed'),
                           ('First warning, fit unavailable', 'U'), ('First warning, incorrect sign', 'I'),
                           ('First warning, correct sign', 'C'), ('Total', 'scheduled')]:
            self.assertIn(cells(label, f[key], r[key]), self.doc)
        for c, a, b, d, e in [(f, 941, 647, 157, 44), (r, 3445, 2200, 394, 201)]:
            self.assertEqual((c['complete_warning'], c['complete_correct']), (a, b))
            self.assertEqual((c['incomplete_warning'], c['partial_correct']), (d, e))
            self.assertEqual(c['unobserved']+c['quiet_observed']+c['I']+c['C'], 5280)
            self.assertEqual(c['C'], b+e)
            self.assertEqual(c['any_warning'], a+d)
            self.assertIn(f'{b:,} of {a:,}', self.doc)
            self.assertIn(f'{e:,} of {d:,}', self.doc)

    def test_order_and_isolated_pairs(self):
        _, f, r = self.counts
        for label, k in zip(('Earlier window', 'Same window', 'Later window', 'No observed control warning'),
                            ORDER, strict=True):
            self.assertIn(cells(label, f[k], f[k+'_correct'], r[k], r[k+'_correct']), self.doc)
        for c, expected in [(f, (620, 493, 39, 10, 0, 681)), (r, (3589, 2297, 65, 21, 1, 2381))]:
            self.assertEqual((c['later']+c['absent'], c['later_correct']+c['absent_correct'],
                              c['isolated'], c['CI'], c['IC'], c['without_isolated']), expected)
            self.assertEqual(c['C']-c['CI']+c['IC'], c['without_isolated'])
            self.assertEqual(sum(c[k] for k in ('CC', 'CI', 'IC', 'II')), c['isolated'])
        self.assertIn(f"{f['without_isolated']} and {r['without_isolated']:,}", self.doc)

    def test_common_warned_sample(self):
        self.assertEqual(self.paired, Counter(CC=369, CI=322, IC=244, II=163))
        for coverage in ('complete', 'partial'):
            for status in ('quiet', 'warned'):
                label = coverage.title()+', '+status
                if label == 'Partial, quiet':
                    label += ' where observed'
                row = [self.selected[coverage, status, k] for k in ('CC', 'CI', 'IC', 'II')]
                self.assertIn(cells(label, sum(row), *row), self.doc)
        _, f, r = self.counts
        self.assertEqual(self.paired['CC']+self.paired['CI'], f['C'])
        right = self.paired['CC']+self.paired['IC']
        self.assertEqual(right, 613)
        self.assertIn(f"{f['C']} correct forward signs and {right} correct rightward signs", self.doc)
        self.assertIn(f"{r['C']-right:,} correct rightward signs", self.doc)

    def test_rates_and_passage_omissions(self):
        expected = [Fraction(69100, 5280), Fraction(240100, 5280), Fraction(171000, 5280),
                    Fraction(69100, 1098), Fraction(240100, 3839)]
        self.assertEqual([x[0] for x in self.ranges], expected+[expected[4]-expected[3]])
        self.assertGreater(self.ranges[2][1], 0)
        self.assertLess(self.ranges[5][1], 0)
        self.assertGreater(self.ranges[5][2], 0)
        for start, label in ((0, 'Per scheduled replay'), (3, 'Per replay with a warning')):
            text = []
            for j, rate in enumerate(self.ranges[start:start+3]):
                fmt = '+.2f' if j == 2 else '.2f'
                a, b, c = [format(float(v), fmt).replace('-', '−') for v in rate]
                text.append(f'{a} ({b} to {c})')
            self.assertIn(cells(label, *text), self.doc)

    def test_reject_inconsistent_schedule(self):
        for key, value in [('forward', 'SSS'), ('right', 'QQQ'), ('forward_fit', 'CC'),
                           ('right_fit', 'CI'), ('encounters', -1), ('encounters', '0'), ('extra', 1)]:
            with self.assertRaises(ValueError):
                summarize([{**self.rows[0], key: value}, *self.rows[1:]], self.groups)
        for t in (self.rows[:-1], self.rows*2, self.rows[1:]):
            with self.assertRaises(ValueError):
                summarize(t, self.groups)
        for t in (self.groups[:-1], self.groups*2, [dict(self.groups[0], forward_correct=0), *self.groups[1:]]):
            with self.assertRaises(ValueError):
                summarize(self.rows, t)

    def test_passage_denominators(self):
        values, equal, parts = passage_summary(self.groups)
        self.assertEqual(passage_summary(self.groups[::-1]), (values, equal, parts))
        sums = [Fraction() for _ in range(4)]
        excess = large = higher = tied = higher_conditional = 0
        minima = []
        for n, quiet, paired, fw, fc, rw, rc in values:
            row = (Fraction(fc, n), Fraction(rc, n), Fraction(fc, fw), Fraction(rc, rw))
            sums = [a+b for a, b in zip(sums, row, strict=True)]
            difference = f'{100*float(row[3]-row[2]):+.2f}'.replace('-', '−')
            self.assertIn(cells(n, f'{fc}/{fw}', f'{rc}/{rw}', rc-fc, difference), self.doc)
            excess += rc-fc
            large += (rc-fc)*(n == 960)
            higher += rc > fc
            tied += rc == fc
            higher_conditional += rc*fw > fc*rw
            self.assertNotEqual(rc*fw, fc*rw)
            minima.append((row[2], fw, fc, quiet, paired))
        self.assertEqual((excess, large, higher, tied, higher_conditional), (1710, 1163, 8, 1, 3))
        self.assertIn(f'{large:,} of the {excess:,} additional correct signs', self.doc)
        self.assertEqual(min(minima)[1:], (99, 1, 89, 1))
        self.assertEqual(max(minima)[1:3], (10, 10))
        self.assertEqual(min(item[1] for item in minima), 10)
        one, = [v for v in read(prior.GROUPS) if v['quiet'] == '89']
        self.assertEqual(int(one['forward_first']), 1)
        a, b, x, y = [100*s/9 for s in sums]
        self.assertEqual(equal, (a, b, b-a, x, y, y-x))
        for i, label in ((0, 'Correct sign with warning per scheduled replay'),
                         (3, 'Correct sign per replay with a warning')):
            f, r, gap = map(float, equal[i:i+3])
            self.assertIn(cells(label, f'{f:.2f}', f'{r:.2f}', f'{gap:+.2f}'.replace('-', '−')), self.doc)

    def test_cross_weighted_rates_and_omissions(self):
        # Switch the rates first, then the weights. Average with the reverse order.
        def direct(rows):
            n, _, _, fw, fc, rw, rc = map(sum, zip(*rows, strict=True))
            x = sum(Fraction(f*b, r) for _, _, _, f, a, r, b in rows)
            y = sum(Fraction(r*a, f) for _, _, _, f, a, r, b in rows)
            sign = 50*((x-fc)/n+(rc-y)/n)
            within = 50*((x-fc)/fw+(rc-y)/rw)
            return (Fraction(100*(rc-fc), n)-sign, sign, within,
                    Fraction(100*rc, rw)-Fraction(100*fc, fw)-within)
        rows, _, parts = passage_summary(self.groups)
        full = direct(rows)
        self.assertEqual(full[0]+full[1], self.ranges[2][0])
        self.assertEqual(full[2]+full[3], self.ranges[5][0])
        leave = [direct(rows[:i]+rows[i+1:]) for i in range(len(rows))]
        for j, part in enumerate(parts):
            points = [v[j] for v in leave]
            self.assertEqual(part, (full[j], min(points), max(points)))
            self.assertIn(f'{float(full[j]):+.2f}'.replace('-', '−')+' points', self.doc)
            if j >= 2:
                self.assertIn(f'{float(min(points)):+.2f} to {float(max(points)):+.2f}'.replace('-', '−'),
                              self.doc)
        # With one passage the mix disappears. With equal sign rates only frequency matters.
        self.assertEqual(split_gaps([(8, 1, 1, 2, 1, 6, 3)]), (25, 0, 0, 0))
        self.assertEqual(split_gaps([(8, 1, 1, 4, 1, 4, 3)]), (0, 25, 50, 0))

    def test_balanced_changes_cannot_erase_known_subset(self):
        # Preserve margins and the simple bounds on each cell but contradict a known success or failure.
        for key, i, j, amount in [('forward_correct', 89, 39, 1), ('right_correct', 89, 39, 8),
                                  ('forward_warn', 159, 39, 4), ('forward_correct', 159, 39, 18)]:
            rows = {int(v['quiet_complete']): dict(v) for v in self.groups}
            rows[i][key] = str(int(rows[i][key])-amount)
            rows[j][key] = str(int(rows[j][key])+amount)
            with self.subTest(key=key, i=i), self.assertRaises(ValueError):
                summarize(self.rows, list(rows.values()))
