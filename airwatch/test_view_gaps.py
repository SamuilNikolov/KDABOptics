"""Rebuild all displayed limits from the published path counts only."""
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import unittest

from .view_gaps import GAPS, TABLE, checked, lines, masks, read, summarize


class GapBounds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read(TABLE)
        cls.panel = summarize(cls.rows)
        cls.doc = (Path(__file__).resolve().parents[1]/'docs/VIEW_GAPS.md').read_text(encoding='utf8')

    def test_allowed_subsets(self):
        for g, n in zip(GAPS, (1, 5, 11), strict=True):
            expected = {sum(2**j for j in slots) for k in range(g+1) for slots in combinations(range(4), k)}
            self.assertEqual(set(masks(g)), expected)
            self.assertEqual(len(masks(g)), n)
        for g in (True, 1., -1, 3):
            with self.assertRaises(ValueError):
                masks(g)

    def test_tables(self):
        shown = [s for s in self.doc.splitlines() if s.startswith('| ') and s[2].isdigit()]
        self.assertEqual(len(shown), 24)
        self.assertEqual(shown, [lines(k, v)[j] for j in (0, 1) for k, v in self.panel.items()])

    def test_mask_and_type_omissions(self):
        for (age, radius, gaps), row in self.panel.items():
            for side, other in [('lo', 'hi'), ('hi', 'lo')]:
                # Construct every retained panel directly from the CSV.
                counts = [0]*10
                for item in self.rows:
                    if (item['condition'], int(item['radius']), int(item['gaps'])) == (age, radius, gaps):
                        i = int(item['path'])-1
                        counts[i] += (int(item['new_'+side]) if item['view'] == 'oblique'
                                      else -int(item['new_'+other]))
                self.assertEqual(row[side+'_counts'], tuple(counts))
                self.assertEqual(row[side], Fraction(100*sum(counts), 2880))
                for kind, removed in [('path', [(i,) for i in range(10)]),
                                      ('type', [(i, i+5) for i in range(5)])]:
                    keep = [[v for i, v in enumerate(counts) if i not in group] for group in removed]
                    rates = [Fraction(100*sum(v), len(v)*288) for v in keep]
                    self.assertEqual(row[side+'_'+kind], (min(rates), max(rates)))
            self.assertLessEqual(row['lo'], row['hi'])
            self.assertGreater(row['lo'], 0)
            self.assertEqual(row['near']['usable_lo'], (2843, 2634, 1957)[gaps])

    def test_one_missing_time(self):
        for timing, oblique, near, gain, positives in (('nominal', 1465, 544, 921, 10),
                                                       ('late100', 1058, 461, 597, 7)):
            r = self.panel[timing, 1, 1]
            self.assertEqual((r['oblique']['new_lo'], r['near']['new_hi']), (oblique, near))
            self.assertEqual((sum(r['lo_counts']), r['positive']), (gain, positives))
            self.assertIn(f'{gain:,} of 2,880', self.doc)
        self.assertEqual(self.panel['late100', 1, 2]['positive'], 5)
        self.assertEqual(sum(self.panel['late100', 1, 2]['lo_counts']), 271)

    def test_missing_duplicate_or_contradictory(self):
        rows = self.rows
        for bad in (rows[:-1], rows+[rows[-1]]):
            with self.assertRaises(ValueError):
                checked(bad)
        for i, changes in [(0, dict(usable_lo='284')), (0, dict(new_lo='0')),
                           (1, dict(new_lo='57')), (1, dict(control_hi='-1')),
                           (1, dict(usable_lo='260')), (1, dict(new_hi='280')),
                           (2, dict(control_hi='39')), (4, dict(usable_hi='284')),
                           (4, dict(radius='01')), (5, dict(gaps='4'))]:
            with self.assertRaises(ValueError):
                checked([*rows[:i], dict(rows[i], **changes), *rows[i+1:]])


if __name__ == '__main__':
    unittest.main()
