"""Verify the frozen-cutoff substitution from public aggregate tables."""
from pathlib import Path
import unittest

from .projection_vector_overlap import (ARMS, COMBINATIONS, GROUPS, SETS, TABLE, USES, read,
                                        reuse, summarize, validation)


DOC = Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_OVERLAP.md'


def cells(*args):
    return '| '+' | '.join(f'{v:,}' if isinstance(v, int) else v for v in args)+' |'


class MatchedPoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.groups, cls.uses = map(read, (TABLE, GROUPS, USES))
        cls.counts = summarize(cls.rows, cls.groups)
        cls.doc = DOC.read_text(encoding='utf8')

    def test_intersections_and_cutoffs(self):
        self.assertEqual(len(self.rows), 81)
        for k in COMBINATIONS:
            line = ['Yes' if bit else '–' for bit in k]
            self.assertIn(cells(*line, *(self.counts[s][k] for s in SETS)), self.doc)
        main, rest = (self.counts[k] for k in SETS)
        self.assertEqual((main[1, 1, 1], rest[1, 1, 1]), (96, 0))
        self.assertEqual((main['same'], main['recordings'], main['histories'], main['peak']), (96, 1, 96, 96))
        self.assertEqual((main['triple_time', '6', '6', '6'], main['triple_time', '10', '10', '10']), (94, 2))
        self.assertIn('at 6 s in 94 histories and at 10 s in two', self.doc)

    def test_exposure_reuse(self):
        c = reuse(self.uses, self.counts)
        self.assertEqual((c['prefix'], c['block'], c['exposures'], c['block_exposures'], c['maximum']),
                         (342, 341, 46, 46, 25))
        self.assertIn(f"{c['prefix']} pairs drawn from {c['exposures']} distinct exposures", self.doc)
        self.assertIn(f"One exposure entered {c['maximum']} histories", self.doc)
        self.assertEqual(sum(int(r['exposures']) for r in self.uses
                             if int(r['prefix_uses']) != int(r['block_uses'])), 1)

    def test_classification_is_separate_from_warning(self):
        c = self.counts['selected']
        self.assertEqual([c['persist', j] for j in range(4)], [95, 0, 1, 0])
        self.assertEqual((c['triple_control_quiet'], c['triple_missing']), (96, 0))
        for arm, old, new, block in [('control', 'out', 'in', 'Q'), ('forward', 'below', 'zero', 'Q'),
                                     ('right', 'above', 'zero', 'W')]:
            self.assertEqual((c[arm, 'triple', old, block], c[arm, 'triple', new, block]), (1, 95))
        self.assertIn('all 96 control warnings and all 96 forward warnings cleared', self.doc)
        self.assertIn('All 96 rightward warnings remained', self.doc)

    def test_table_margins(self):
        for subset, c in self.counts.items():
            label = subset.title()+', '
            for arm, name in zip(ARMS, ('control', 'forward', 'rightward'), strict=True):
                n, u, q, w, stayed = (c['scheduled'], c[arm, 'unusable'], c[arm, 'quiet'], c[arm, 'warn'],
                                      c[arm, 'block', 'W'])
                self.assertEqual(n, u+q+w)
                self.assertEqual(w, stayed+c[arm, 'block', 'Q'])
                self.assertEqual(c[arm, 'substitute', 'missing'], 0)
                self.assertIn(cells(label+name, n, u, q, w, stayed), self.doc)
                terms = ('out', 'in') if arm == 'control' else ('above', 'below', 'zero')
                for term in terms[:-1]:
                    event = 'excludes origin' if term == 'out' else term+' zero'
                    a, b, d, e = (c[arm, k, term] for k in ('measured', 'lost', 'gained', 'substitute'))
                    self.assertEqual(a-b+d, e)
                    overlap = sum(c[arm, 'pair', original, term, 'W'] for original in terms)
                    self.assertIn(cells(label+name+' '+event, a, b, d, e, overlap), self.doc)

    def test_failures(self):
        changed = dict(self.rows[0], control_first='14')
        with self.assertRaises(ValueError):
            summarize([changed, *self.rows[1:]], self.groups)
        with self.assertRaises(ValueError):
            summarize(self.rows, [dict(self.groups[0], histories='95'), self.groups[1]])
        with self.assertRaises(ValueError):
            summarize(self.rows+self.rows[:1], self.groups)
        with self.assertRaises(ValueError):
            reuse([dict(self.uses[0], block_uses='97')]+self.uses[1:], self.counts)
        with self.assertRaises(ValueError):
            validation(('6', 'out', 'missing', 'Q', '6', 'below', 'zero', 'Q', '6', 'below', 'zero', 'W'))


if __name__ == '__main__':
    unittest.main()
