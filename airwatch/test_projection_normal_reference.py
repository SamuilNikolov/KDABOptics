"""Audit the two error definitions on the same first warnings, using only public frequencies."""
from collections import Counter
from pathlib import Path
import unittest

from .projection_normal import rates, omissions
from .projection_normal_reference import PAIRS, SUMMARY, TABLE, comparison, read, summarize, verify


def table(*cells):
    return '| '+' | '.join(f'{v:,}' if type(v) is int else str(v) for v in cells)+' |'


def pretty(x):
    return f'{x:.2f}'.replace('-', '−')


class PairedTargets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.summary = read(TABLE), read(SUMMARY)
        cls.totals, cls.groups = summarize(cls.rows)
        cls.stats = verify(cls.summary, cls.totals)
        path = Path(__file__).resolve().parents[1]/'docs/PROJECTION_NORMAL_REFERENCE.md'
        cls.doc = path.read_text(encoding='utf8')

    def test_schedules_and_tails(self):
        self.assertEqual((len(self.groups), len(self.rows), len(self.summary)), (9, 487, 28))
        for arm, c in self.totals.items():
            n = dict(control=602, forward=1098, right=3839, left=3839)[arm]
            self.assertEqual((c['scheduled'], c['unusable'], c['warn']), (5280, 1441, n))
            self.assertEqual((c['tail', True, True], c['tail', True, False], c['tail', False, True]),
                             (96, 0, 0))
            self.assertEqual(c['report_error', 'within'], n-96)
            self.assertEqual(self.groups[1][arm]['report_error', 4], 96)
            self.assertEqual(c['tie'], 0)
            onsets = Counter()
            for row in self.rows:
                if row['stream'] == arm and row['report_error'] == '4':
                    onsets[row['first']] += int(row['encounters'])
            self.assertEqual(onsets, Counter({'6': 94, '10': 2}))
            self.assertEqual(c['change', True, False], 0)
        f = self.totals['forward']
        self.assertEqual((f['report_target', 'within'], f['measured']), (650, 995))
        self.assertIn(f"{100*f['measured']/f['warn']:.2f}%", self.doc)

    def test_public_counts_and_percentages(self):
        for arm, c in self.totals.items():
            def cells(k):
                return [c[k, a, b] for a, b in PAIRS]
            self.assertIn(table(arm.title(), c['quiet'], c['warn'], *cells('change')), self.doc)
            self.assertIn(table(arm.title(), *cells('zero_check'), c['measured'], c['zero']), self.doc)
            for k, label in [('shift_error', 'Shift'), ('report_error', 'Report')]:
                omitted = omissions(self.totals, self.groups, arm, k)
                self.assertEqual(len(omitted), 9)
                self.assertIn(table(arm.title(), label, c[k, 'within'], *map(pretty, rates(c, k)),
                                    f'{min(omitted):.2f}–{max(omitted):.2f}'), self.doc)

    def test_printed_distances(self):
        for arm in self.totals:
            def triple(name):
                return ' / '.join(map(pretty, self.stats[arm, name][0]))
            target = [pretty(self.stats[arm, name][0][1]) for name in ('shift_target', 'report_target')]
            self.assertIn(table(arm.title(), *target, triple('shift_error'), triple('report_error')), self.doc)
            self.assertIn(table(arm.title(), triple('image'), triple('motion'), triple('noise')), self.doc)

    def test_zero_competitor_uses_the_report_target(self):
        self.assertEqual(comparison(2., -2., 2.), (1, -1, 1, 'tie'))
        self.assertEqual(comparison(-7., -4., 3.), (-2, -1, 1, 'zero'))
        self.assertEqual(comparison(0., 4., -5.), (0, 1, -1, 'measured'))

    def test_corruption(self):
        for rows in (self.rows[:-1], self.rows+self.rows[:1]):
            with self.assertRaises(ValueError):
                summarize(rows)
        for changes in (dict(first='6'), dict(row='00'), dict(report_error='5'), dict(shift_error='4'),
                        dict(closer='tie', report_target='3'), dict(encounters='0')):
            with self.assertRaises(ValueError):
                summarize([dict(self.rows[0], **changes), *self.rows[1:]])
        for changes in (dict(warnings='1'), dict(median_m='nan'), dict(p90_abs_m='3.9'),
                        dict(median_abs_m='1.8'), dict(bin_0='1')):
            with self.assertRaises(ValueError):
                verify([dict(self.summary[0], **changes), *self.summary[1:]], self.totals)
        with self.assertRaises(ValueError):
            verify(self.summary[:-1], self.totals)
