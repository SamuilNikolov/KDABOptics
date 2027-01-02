"""Check the matched-count sign comparison without the simulation archives."""
from collections import Counter
from fractions import Fraction
from itertools import product
from math import comb
from pathlib import Path
import unittest

from .projection_vector_span import (CHOICES, RULES, TABLE, anchored, lines, percent, read, select,
                                     sensitivity, summarize)


class Selections(unittest.TestCase):
    def test_all_receipt_masks(self):
        tested = 0
        for mask in product((False, True), repeat=12):
            times = tuple(i for i, used in enumerate(mask) if used)
            if min(sum(mask[i:i+4]) for i in (0, 4, 8)) < 2:
                with self.assertRaises(ValueError):
                    select(times)
                continue
            tested += 1
            k, n = sum(mask[:4]), len(times)
            picks = select(times)
            self.assertEqual(tuple(picks), RULES)
            self.assertEqual(picks['early'], tuple(s for s in times if s < 4))
            self.assertEqual(picks['late'], times[-k:])
            self.assertEqual(picks['all'], times)
            expected = tuple(times[min(range(n), key=lambda r: abs(r*(k-1)-j*(n-1)))]
                             for j in range(k))
            self.assertEqual(picks['spread'], expected)
            choices = anchored(times)
            self.assertIn(expected, choices)
            self.assertEqual(len(choices), comb(n-2, k-2))
            self.assertEqual(len(set(choices)), len(choices))
            for choice in choices:
                self.assertEqual((choice[0], choice[-1]), (times[0], times[-1]))
                self.assertEqual(choice, tuple(t for t in times if t in choice))
                self.assertEqual(len(choice), k)
        self.assertEqual(tested, 11**3)

    def test_middle_tie_and_missing_packets(self):
        self.assertEqual(select((0, 2, 3, 5, 6, 8, 10, 11))['spread'], (0, 5, 11))
        self.assertEqual(anchored((0, 3, 4, 7, 9, 10)), ((0, 10),))
        self.assertEqual(select(range(12))['spread'], (0, 4, 7, 11))

    def test_invalid_times(self):
        for times in ((0, 0, 5, 6, 9, 11), (0, 3, 7, 4, 9, 10), (0, 3, 5, 6, 10, 12),
                      (0, True, 4, 5, 8, 9), (0, 1, 4., 5, 8, 9), ()):
            with self.assertRaises(ValueError):
                select(times)


class SpanComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read(TABLE)
        cls.alts = read(CHOICES)
        cls.data = summarize(cls.rows, cls.alts)
        cls.text = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_SPAN.md').read_text(
            encoding='utf8')

    def test_tables_and_intersections(self):
        rows = [r for r in self.text.splitlines() if r.startswith('| ') and r.split('|')[1].strip()
                not in ('Sample', 'Group')]
        self.assertEqual(rows, list(lines(self.data)))
        c, q, sizes, groups, _ = self.data
        self.assertEqual(c, sum(sizes.values(), Counter()))
        self.assertEqual((c['count'], q['count'], (c-q)['count']), (3445, 2971, 474))
        self.assertEqual(tuple(c[k] for k in RULES), (1135, 3144, 1394, 3105))
        self.assertEqual(tuple(q[k] for k in RULES), (982, 2732, 1199, 2680))
        self.assertEqual((c['spread']-c['es'], c['early']-c['es']), (2085, 76))
        self.assertEqual((c['all']-c['ea'], c['early']-c['ea']), (2071, 101))
        self.assertEqual((c['fixed_pairs'], c['pairs'], c['early_s'], c['span_s']), (11766, 34964, 9215, 36739))
        for rule in RULES:
            self.assertEqual(c[rule+'_u'], 0)
            self.assertIn(f"{float(percent(c, rule)):.2f}%", self.text)

    def test_passage_dependence(self):
        c, _, _, groups, _ = self.data
        *values, positive = sensitivity(groups)
        self.assertEqual(positive, 9)
        self.assertEqual([round(float(x), 2) for x in values], [58.91, 57.36, 59.98])
        for x in values:
            self.assertIn(f'{float(x):.2f}', self.text)
        remaining = c-groups[-1]
        self.assertEqual((c['spread']-c['all'], remaining['spread']-remaining['all'],
                          remaining['count']), (39, -6, 2536))

    def test_equal_weight_per_encounter(self):
        c, *_, a = self.data
        self.assertEqual(tuple(a[f] for f in ('trials', 'success', 'unavailable', 'always', 'some', 'never')),
                         (71773, 65555, 0, 2837, 467, 141))
        total = sum(Fraction(int(r['success'])*int(r['count']), int(r['trials'])) for r in self.alts)
        self.assertEqual(percent(a, 'weighted'), total*100/c['count'])
        self.assertEqual(a['trials']+3*c['count'], 82108)
        for value in (total/c['count'], a['success']/a['trials']):
            self.assertIn(f'{100*float(value):.2f}%', self.text)

    def test_impossible_combinations(self):
        for rows, alts in ((self.rows[:-1], self.alts), (self.rows, self.alts[:-1]),
                           (self.rows*2, self.alts), (self.rows, self.alts*2)):
            with self.assertRaises(ValueError):
                summarize(rows, alts)
        for field in ('k', 'es', 'late_s', 'span_s', 'pairs', 'early_u', 'ea', 'spread'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                summarize([dict(self.rows[0], **{field: '12'}), *self.rows[1:]], self.alts)
        for field in ('k', 'n', 'trials', 'unavailable', 'never', 'always', 'success', 'spread'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                summarize(self.rows, [dict(self.alts[0], **{field: '12'}), *self.alts[1:]])


if __name__ == '__main__':
    unittest.main()
