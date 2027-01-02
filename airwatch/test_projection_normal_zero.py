"""Check the constant-zero benchmark using only published frequencies."""
from pathlib import Path
import unittest

from .projection_normal_zero import TABLE, comparison, passage_changes, read, summarize


class ZeroBaseline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read(TABLE)
        cls.totals, cls.groups = summarize(cls.rows)
        cls.doc = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_NORMAL.md').read_text(encoding='utf8')

    def test_paired_table(self):
        self.assertEqual(len(self.rows), 130)
        self.assertEqual(sum(c['warn'] for c in self.totals.values()), 9378)
        for arm, c in self.totals.items():
            label = 'None' if arm == 'control' else arm.title()
            values = [c['within', a, b] for a in (True, False) for b in (True, False)]
            self.assertEqual(sum(values), c['warn'])
            self.assertEqual(c['tie'], 0)
            self.assertEqual(c['scalar']+c['zero'], c['warn'])
            line = ' | '.join(f'{v:,}' for v in [*values, c['scalar'], c['zero']])
            self.assertIn(f"| {label} | {line} |", self.doc)
            if arm in ('right', 'left'):
                self.assertEqual((c['zero_within'], c['scalar_within'], c['scalar']), (0, 3574, 3743))
                self.assertEqual(passage_changes(self.groups, arm), (9, 0, 0))
            elif arm == 'forward':
                self.assertEqual((c['zero_within'], c['scalar_within'], c['scalar']), (1098, 966, 867))
                self.assertEqual(passage_changes(self.groups, arm), (0, 3, 6))
                self.assertIn(f"at all {c['warn']:,} forward warnings", self.doc)
            else:
                self.assertEqual((c['zero_within'], c['scalar']), (602, 0))
                continue
            self.assertIn(f"{c['scalar']:,} of {c['warn']:,}", self.doc)
            self.assertIn(f"({100*c['scalar']/c['warn']:.2f}%)", self.doc)

    def test_absence_of_rounding_or_sign_preference(self):
        for s in (-1, 1):
            self.assertEqual(comparison(s*4.999999, -5.), (s, 1, 'scalar'))
            self.assertEqual(comparison(s*5., 5.), (s, 1, 'tie'))
            self.assertEqual(comparison(s*5.000001, -5.), (2*s, 1, 'zero'))
        self.assertEqual(comparison(0., 0.), (0, 0, 'tie'))

    def test_inconsistent_rows(self):
        for key in (dict(closer='scalar'), dict(zero='1'), dict(row='0'),
                    dict(encounters='0'), dict(scalar='-3')):
            with self.assertRaises(ValueError):
                summarize([dict(self.rows[0], **key), *self.rows[1:]])
        with self.assertRaises(ValueError):
            summarize(self.rows+self.rows[:1])


if __name__ == '__main__':
    unittest.main()
