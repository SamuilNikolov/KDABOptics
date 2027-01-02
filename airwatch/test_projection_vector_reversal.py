"""Verify the paired transitions, including the two different first-warning axes."""
from pathlib import Path
import unittest

from .projection_vector_reversal import (TABLE, contribution, lines, read, sensitivity, summarize)


class SignReversal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read(TABLE)
        cls.data = summarize(cls.rows)
        cls.text = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_REVERSAL.md').read_text(
            encoding='utf8')

    def test_tables(self):
        rows = [r for r in self.text.splitlines() if r.startswith('| ') and r.split('|')[1].strip()
                not in ('Sample', 'Passage')]
        self.assertEqual(rows, list(lines(self.data)))
        self.assertEqual(len(self.rows), 247)

    def test_time_and_denominators(self):
        wide, all_complete, quiet, warned, groups = self.data
        self.assertEqual((wide['n'], wide['normal', 'B'], wide[0, 'B']), (3839, 3743, 1269))
        self.assertEqual(all_complete, quiet+warned)
        for c, expected in zip((all_complete, quiet, warned), ((1135, 2287, 3105), (982, 1982, 2680),
                                                               (153, 305, 425)), strict=True):
            self.assertEqual(tuple(c[i, 'B'] for i in range(3)), expected)
            self.assertFalse(any(c[i, 'U'] for i in range(3)))
            for j in (1, 2):
                self.assertEqual(c[j, 'B']-c[0, 'B'], c[j, 'gain']-c[j, 'loss'])
        for j in range(3):
            self.assertIn(f"{100*all_complete[j, 'B']/all_complete['n']:.2f}%", self.text)
        delta = []
        for j in (0, 2):
            short = quiet[j, 'B']/quiet['n']
            self.assertIn(f"{100*short:.2f}%", self.text)
            delta.append(f"{100*(short-all_complete[j, 'B']/all_complete['n']):.2f}")
        self.assertIn('increased these rates by '+' and '.join(delta)+' percentage points', self.text)
        for n in (wide['n'], 5280):
            for i in (0, 'normal'):
                self.assertIn(f"{100*wide[i, 'B']/n:.2f}%", self.text)
        self.assertEqual((all_complete[2, 'gain'], all_complete[2, 'loss']), (2071, 101))
        *rates, count = sensitivity(groups)
        self.assertEqual(count, 9)
        self.assertEqual([round(float(x), 2) for x in rates], [57.18, 56.05, 60.21, 58.89])
        for x in rates:
            self.assertIn(f'{float(x):.2f}', self.text)

    def test_transitions(self):
        for path, expected in (('RLB', (1, 0, 0)), ('BLR', (0, 1, 0)), ('RRL', (0, 0, 0)),
                               ('UBB', (0, 0, 1)), ('BLB', (0, 0, 0))):
            c = contribution(path)
            self.assertEqual(tuple(c[2, f] for f in ('gain', 'loss', 'missing')), expected)

    def test_reject_inconsistent_counts(self):
        first = next(r for r in self.rows if r['course'] == 'BBB')
        for change in (dict(first='10'), dict(coverage='partial'), dict(control_warn='1'),
                       dict(course='BUB'), dict(course='RBB'), dict(normal='R'),
                       dict(course='BBL'), dict(encounters='0'), dict(encounters='07')):
            rows = [dict(r, **change) if r is first else r for r in self.rows]
            with self.assertRaises(ValueError):
                summarize(rows)
        for rows in (self.rows[:-1], self.rows+[first]):
            with self.assertRaises(ValueError):
                summarize(rows)


if __name__ == '__main__':
    unittest.main()
