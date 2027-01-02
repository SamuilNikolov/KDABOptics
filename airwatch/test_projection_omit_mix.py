"""Reproduce the passage contrasts without exposing tracks or report histories."""
from fractions import Fraction
import unittest

from . import projection_omit_nearest as timing
from .projection_omit_mix import TABLE, by_alignment, contrast, rates, read, standardize, summarize


class PassageTests(unittest.TestCase):
    def test_alignment_weights(self):
        x = by_alignment(read(timing.TABLE))
        p = summarize(read(TABLE))
        for arm, n, m, d, e, equal in [('control', 2975, 4622, -9, -12, -.28),
                                        ('forward', 2761, 4328, -89, 126, -.16),
                                        ('rear', 2761, 4328, 46, -98, -.30)]:
            r = x[arm]
            self.assertEqual((r['lower_n'], r['upper_n'], r['lower_net'], r['upper_net']), (n, m, d, e))
            self.assertEqual(r['pooled'], p[arm]['pooled'][0])
            self.assertEqual(r['balanced'], Fraction(d*m+e*n, 2*m*n))
            self.assertEqual(r['composition'], r['pooled']-r['balanced'])
            self.assertEqual(round(float(100*r['balanced']), 2), equal)
        self.assertLess(x['forward']['balanced'], 0)
        self.assertGreater(x['forward']['pooled'], 0)

    def test_alignment_standardization(self):
        for a, b in [((1, -1), (10, 9)), ((5, 2), (5, -2)), ((2, 1), (4, 2))]:
            orig = standardize(a, b)
            reverse = standardize(b, a)
            self.assertEqual(orig['upper_share']+reverse['upper_share'], 1)
            for name in ('pooled', 'balanced', 'composition'):
                self.assertEqual(orig[name], reverse[name])
            if a[0] == b[0] or a[1]*b[0] == b[1]*a[0]:
                self.assertEqual(orig['composition'], 0)
        for bad in ((0, 0), (3, -4), (3, 4), (2., 1), (4, True)):
            with self.assertRaises(ValueError):
                standardize(bad, (1, 1))

    def test_denominators(self):
        x = [(100, 25, -5), (300, 225, 45)]
        r = rates(x)
        self.assertEqual(r['equal'], 0)
        self.assertEqual(r['pooled'], Fraction(4, 25))
        self.assertEqual(r['schedule_equal'], Fraction(1, 10))
        self.assertEqual(r['coverage'], Fraction(5, 8))
        self.assertEqual(r['equal_coverage'], Fraction(1, 2))
        c = contrast(x)
        self.assertEqual(c['pooled'][1:], (Fraction(-1, 5), Fraction(1, 5)))
        self.assertEqual(c['signs'], (1, 0, 1))
        for g in ([], [(1, 0, 0)], [(1, 2, 1)], [(5, 1, -2)]):
            with self.assertRaises(ValueError):
                rates(g)

    def test_weights_and_omissions(self):
        rows = read(TABLE)
        result = summarize(rows)
        self.assertEqual(result, summarize(rows[::-1]))
        for k, net, n, signs in [('forward', 37, 7089, (6, 1, 2)), ('rear', -52, 7089, (1, 0, 8)),
                                 ('control', -21, 7597, (1, 4, 4))]:
            r = result[k]
            self.assertEqual(r['pooled'][0], Fraction(net, n))
            self.assertEqual(r['coverage'][0], Fraction(n, 15840))
            self.assertEqual(r['signs'], signs)
            for name in ('pooled', 'equal', 'schedule_equal'):
                self.assertTrue(all(v*net > 0 for v in r[name]))
            # Independently remove the frequency of one group from numerator and denominator.
            raw = [(int(t['closer_only'])-int(t['farther_only']), int(t['eligible']))
                   for t in rows if t['outcome'] == k for _ in range(int(t['passages']))]
            leave = [Fraction(net-d, n-m) for d, m in raw]
            self.assertEqual((min(leave), max(leave)), r['pooled'][1:])
            rates_by_passage = [Fraction(d, m) for d, m in raw]
            self.assertEqual(r['equal'], (sum(rates_by_passage)/9,
                             (sum(rates_by_passage)-max(rates_by_passage))/8,
                             (sum(rates_by_passage)-min(rates_by_passage))/8))

    def test_published_ranges(self):
        result = summarize(read(TABLE))
        for arm, pooled, equal in [('forward', [.52, .14, .72], [1.15, .59, 1.59]),
                                   ('rear', [-.73, -1.03, -.61], [-1.26, -1.43, -1.12]),
                                   ('control', [-.28, -.37, -.13], [-.38, -.45, -.19])]:
            for name, expected in [('pooled', pooled), ('equal', equal)]:
                self.assertEqual([round(float(100*x), 2) for x in result[arm][name]], expected)

    def test_reject_incomplete_or_incompatible_groups(self):
        rows = read(TABLE)
        for values in (rows[1:], rows+rows[:1]):
            with self.assertRaises(ValueError):
                summarize(values)
        for change in (dict(eligible=0), dict(eligible=1441), dict(scheduled=1450), dict(passages=0),
                       dict(closer_only=3), dict(outcome='other'), dict(farther_only=-1)):
            with self.assertRaises(ValueError):
                summarize([dict(rows[0], **change), *rows[1:]])
        rear = [dict(r) for r in rows if r['outcome'] == 'rear']
        rear[0]['eligible'] = int(rear[0]['eligible']) + 1
        rear[1]['eligible'] = int(rear[1]['eligible']) - 1
        with self.assertRaises(ValueError):
            summarize([r for r in rows if r['outcome'] != 'rear'] + rear)
