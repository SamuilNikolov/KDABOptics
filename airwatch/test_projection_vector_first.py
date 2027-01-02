"""Check both stopping rules, their retrospective selection and the reference counts."""
from collections import Counter
from fractions import Fraction
from pathlib import Path
import unittest

from .projection_vector_first import GROUPS, TABLE, TIMES, classify, read, summarize


class WarningDirection(unittest.TestCase):
    def setUp(self):
        self.rows = read(TABLE)
        self.groups = read(GROUPS)
        self.cells, self.joint, self.delta = summarize(self.rows, self.groups)

    def test_denominators_and_transitions(self):
        self.assertEqual(len(self.rows), 93)
        self.assertTrue(all('U' not in r['forward_signs']+r['right_signs'] for r in self.rows))
        self.assertEqual(sum(int(r['encounters']) for r in self.rows if r['forward_window'] == '0'), 2473)
        for k, expected in {
            'forward': (498, 402, 368, 340, 62, 28, 68),
            'right': (498, 286, 459, 262, 24, 197, 15),
            'all_right': (2971, 1887, 2809, 1773, 114, 1036, 48),
            6: (118, 56, 43, 21, 35, 22, 40),
            10: (143, 131, 110, 104, 27, 6, 6),
            14: (237, 215, 215, 215, 0, 0, 22),
        }.items():
            c = self.cells[k]
            self.assertEqual(tuple(c[x] for x in ('n', 'first', 'final', 'CC', 'CI', 'IC', 'II')), expected)
            self.assertEqual(c['unavailable']+c['final_unavailable'], 0)
            self.assertEqual(c['IC']-c['CI'], c['final']-c['first'])
        self.assertEqual(sum((self.cells[t] for t in TIMES), Counter()), self.cells['forward'])
        self.assertEqual(classify('U', 'C')['IC'], 0)
        self.assertEqual(classify('U', 'C')['unavailable'], 1)
        with self.assertRaises(ValueError):
            classify('x', 'C')

    def test_common_cutoffs(self):
        self.assertEqual(self.joint['own'], Counter(CC=207, CI=195, IC=79, II=17))
        self.assertEqual(self.cells[10]['n']+self.cells[14]['n'], 380)
        for key, f, r in [('own', 402, 286), ('six', 298, 286), ('later', 402, 365), ('final', 368, 459)]:
            v = self.joint[key]
            self.assertEqual(sum(v.values()), 498)
            self.assertEqual(v['CC']+v['CI'], f)
            self.assertEqual(v['CC']+v['IC'], r)
        for k, difference, limits in [('first', -116, (-27.00, -18.16)), ('final', 91, (16.25, 19.95))]:
            mean, low, high = self.delta[k]
            self.assertEqual(mean, Fraction(difference*100, 498))
            self.assertEqual((round(float(low), 2), round(float(high), 2)), limits)

    def test_bad_rows(self):
        for key, v in [('forward_window', 4), ('right_window', 2), ('forward_signs', 'CUC'),
                       ('right_signs', 'ICC'), ('encounters', '0545'), ('extra', 0), ('encounters', -1)]:
            with self.assertRaises(ValueError):
                summarize([{**self.rows[0], key: v}]+self.rows[1:], self.groups)
        for data in (self.rows[1:], self.rows+self.rows[:1]):
            with self.assertRaises(ValueError):
                summarize(data, self.groups)
        for groups in (self.groups[1:], self.groups[::-1]+self.groups[:1],
                       [dict(self.groups[0], right_first=0)]+self.groups[1:]):
            with self.assertRaises(ValueError):
                summarize(self.rows, groups)

    def test_report_rows(self):
        doc = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_FIRST.md').read_text(encoding='utf8')
        for label, key in [('Forward', 'forward'), ('Rightward', 'right'), ('All rightward', 'all_right')]:
            c = self.cells[key]
            self.assertIn('| '+label+' | '+' | '.join(f'{c[k]:,}' for k in
                ('n', 'first', 'final', 'CC', 'CI', 'IC', 'II'))+' |', doc)
        for label, key in [('At 6 s', 'six'), ('At each first warning', 'own'),
                           ('At the first forward warning', 'later'), ('At 14 s', 'final')]:
            v = self.joint[key]
            self.assertIn(f"| {label} | {v['CC']+v['CI']} | {v['CC']+v['IC']} | {v['CC']} | "
                          f"{v['CI']} | {v['IC']} | {v['II']} |", doc)
        for t in TIMES:
            v = self.cells[t]
            self.assertIn(f"| {t} s | {v['n']} | {v['first']} | {v['final']} | {v['CI']} | {v['IC']} |", doc)
        for values in self.delta.values():
            for value in values:
                self.assertIn(f"{float(value):+.2f}".replace('-', '−'), doc)
