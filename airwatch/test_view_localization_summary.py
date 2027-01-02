"""Verify the comparison and its printed limits from aggregate public counts only."""
from fractions import Fraction
from pathlib import Path
import unittest

from .view_localization_summary import TABLE, line, read, summarize


class ViewLimits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read(TABLE)
        cls.panel = summarize(cls.rows)
        cls.doc = (Path(__file__).resolve().parents[1]/'docs/VIEW_LOCALIZATION.md').read_text(encoding='utf8')

    def test_tables(self):
        printed = [s for s in self.doc.splitlines() if s.startswith('| ') and s[2].isdigit()]
        self.assertEqual(len(printed), 16)
        self.assertEqual(printed, [line(r, v) for (_, r), v in self.panel.items()])

    def test_at_one_unit(self):
        for age, expected, excess, ties in (
                ('nominal', (77, 179, 174, 72, 54, 120, 209, 190, 59, 44), 11, []),
                ('late100', (76, 166, 146, 6, 0, 105, 172, 160, 0, 0), 16, [5, 9, 10])):
            cell = self.panel[age, 100]
            self.assertEqual(expected, cell['lower'])
            self.assertEqual([i+1 for i, d in enumerate(cell['lower']) if d == 0], ties)
            self.assertEqual(cell['low'], Fraction(sum(expected)*100, 2880))
            near, oblique = cell['near'], cell['oblique']
            self.assertEqual(near['separate_possible']-near['new_possible'], excess)
            self.assertEqual(oblique['separate_possible'], oblique['new_possible'])
            for k, groups in (('omit_path', expected),
                              ('omit_type', [x+y for x, y in zip(expected[:5], expected[5:])])):
                def omit(v):
                    return Fraction(100*(sum(expected)-v), 2880-2880//len(groups))
                self.assertEqual(cell[k], (omit(max(groups)), omit(min(groups))))
                lo, hi = cell[k]
                self.assertIn(f'{float(lo):.2f} to {float(hi):.2f}', self.doc)

    def test_sign_and_extremes(self):
        for age, last in [('nominal', 200), ('late100', 150)]:
            for (condition, r), c in self.panel.items():
                if condition != age:
                    continue
                self.assertEqual(c['low'] > 0, r <= last)
                self.assertEqual(c['high'] > c['low'], r > 0)
                self.assertEqual(c['high'], Fraction(100*sum(c['upper']), 2880))
                self.assertEqual(c['positive'], sum(x > 0 for x in c['lower']))

    def test_missing_duplicate_unmatched_or_inconsistent(self):
        rows = self.rows
        for bad in (rows[:-1], rows+[rows[0]], [dict(rows[0], control='34')]+rows[1:],
                    [dict(rows[0], supported='286')]+rows[1:],
                    [rows[0], dict(rows[1], control_possible='32')]+rows[2:],
                    [rows[0], dict(rows[1], separate_possible='76')]+rows[2:],
                    [dict(rows[0], new_always='55')]+rows[1:],
                    [dict(rows[0], new_possible='285')]+rows[1:]):
            with self.assertRaises(ValueError):
                summarize(bad)


if __name__ == '__main__':
    unittest.main()
