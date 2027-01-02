"""Check all printed margins and contrasts with no private files or numerical packages."""
from fractions import Fraction
from pathlib import Path
import unittest

from .projection_vector_ellipse import (ARMS, GROUPS, RULES, TABLE, passages, rates, read,
                                        sensitivity, totals, validate)


DOC = Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_ELLIPSE.md'


def cells(*values):
    return '| '+' | '.join(f'{v:,}' if isinstance(v, int) else v for v in values)+' |'


def fmt(x, signed=False):
    return format(float(x), '+.2f' if signed else '.2f').replace('-', '−')


class PublicEllipses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.groups = read(TABLE), read(GROUPS)
        cls.counts = totals(cls.rows)
        cls.v, cls.sums = passages(cls.groups, cls.counts)
        cls.doc = DOC.read_text(encoding='utf8')

    def test_denominators(self):
        self.assertEqual(len(self.rows), 125)
        for arm, quiet, warned in zip(ARMS, (3237, 2741, 0), (602, 1098, 3839), strict=True):
            c = self.counts[arm]
            self.assertEqual((c['scheduled'], c['unusable'], c['quiet'], c['warn'], c['U']),
                             (5280, 1441, quiet, warned, 0))
            self.assertEqual(c['6']+c['10']+c['14'], warned)
            for rule in RULES:
                self.assertEqual(sum(c[rule, k] for k in 'XPNZ'), warned)
                for k in ('P', 'N', 'origin', 'truth'):
                    self.assertEqual(c[rule, k]-c[RULES[0], k], c[rule, k, 'gain']-c[rule, k, 'loss'])

    def test_rates_and_joint_exclusions(self):
        rule = RULES[0]
        for label, field in (('Positive point estimate', 'C'), ('Interval above zero', 'P'),
                             ('Interval below zero', 'N'), ('Interval contains zero', 'Z'),
                             ('Ellipse excludes the origin', 'origin'),
                             ('Ellipse excludes the applied vector', 'truth')):
            line = [label]
            for arm in ARMS[1:]:
                c = self.counts[arm]
                n = c['C'] if field == 'C' else c[rule, field]
                line.extend([n, fmt(Fraction(100*n, c['scheduled'])), fmt(Fraction(100*n, c['warn']))])
            self.assertIn(cells(*line), self.doc)
        for arm, expected in zip(ARMS[1:], [(4, 16, 102, 645), (42, 68, 99, 3630)], strict=True):
            c = self.counts[arm]
            self.assertEqual((c[rule, 'P10'], c[rule, 'P11'], c[rule, 'N11'],
                              c[rule, 'Z10']+c[rule, 'Z11']), expected)
        self.assertIn('only 4 and 42', self.doc)

    def test_passage_table_and_influence(self):
        for v in self.v:
            n, _, _, fw, _, rw, _, cw, out, fp, fn, rp, rn = v[:13]
            self.assertIn(cells(n, f'{out}/{cw}', f'{fp}/{fw}', f'{fn}/{fw}', f'{rp}/{rw}', f'{rn}/{rw}'),
                          self.doc)
            self.assertGreater(rates(v, RULES[0])[7], 0)
        largest = max(self.v, key=lambda x: x[10])
        self.assertEqual(largest[8:13], (96, 0, 96, 1, 96))
        left = [x-y for x, y in zip(self.sums, largest, strict=True)]
        for a, b in [(10, 3), (12, 5), (8, 7)]:
            self.assertIn(f'{left[a]} of {left[b]:,}', self.doc)
        self.assertLess(self.sums[9], self.sums[10])
        self.assertGreater(left[9], left[10])

    def test_omissions(self):
        primary, wide, iid = [sensitivity(self.v, self.sums, rule) for rule in RULES]
        for x, lo, hi in (primary[4], primary[7], wide[7], iid[7]):
            self.assertIn(fmt(x), self.doc)
            self.assertIn(f'{fmt(lo)} to {fmt(hi)}', self.doc.replace('+', ''))
        self.assertEqual(primary[0][0], Fraction(15200, 5280))
        self.assertEqual(primary[1][0], Fraction(15200, 602))
        self.assertIn('2.88% of all scheduled controls and 25.25%', self.doc)
        self.assertIn(f'{fmt(primary[1][1])}% to {fmt(primary[1][2])}%', self.doc)
        empty = [0]*len(self.sums)
        self.assertEqual(rates(empty, RULES[0]), (None,)*11)

    def test_paired_changes(self):
        for rule, name, reference in [('three', 'Wider', (126, 0, 26)), ('independent', 'Independent', (250, 103, 5))]:
            c = self.counts['control']
            self.assertEqual((c[rule, 'origin'], c[rule, 'origin', 'gain'], c[rule, 'origin', 'loss']), reference)
            for arm, label in [('forward', 'forward'), ('right', 'rightward')]:
                c = self.counts[arm]
                line = [name+', '+label]
                for k in 'PN':
                    line.extend([c[rule, k], f"{c[rule, k, 'gain']} / {c[rule, k, 'loss']}"])
                self.assertIn(cells(*line, c[rule, 'Z'], c[rule, 'origin'], c[rule, 'truth']), self.doc)

    def test_invalid_outcomes(self):
        for sample in [('control', '6', '-', 'X01', 'X00', 'X00'),
                       ('right', '10', 'I', 'N10', 'Z10', 'Z11'),
                       ('right', 'quiet', 'U', '-', '-', '-'),
                       ('forward', '14', 'C', 'Z10', 'P10', 'Z00'),
                       ('forward', '14', 'C', 'P00', 'Z00', 'Z00'),
                       ('forward', '6', 'I', 'Z10', 'Z11', 'Z00')]:
            with self.assertRaises(ValueError):
                validate(*sample)
        validate('right', '10', 'U', '-', '-', '-')
        with self.assertRaises(ValueError):
            totals(self.rows[:-1])
        with self.assertRaises(ValueError):
            totals(self.rows+[self.rows[0]])
        with self.assertRaises(ValueError):
            passages([dict(self.groups[0], correlated_forward_N=2), *self.groups[1:]], self.counts)


if __name__ == '__main__':
    unittest.main()
