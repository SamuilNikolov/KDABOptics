"""Check the deidentified joint frequencies and passage signs without external dependencies."""
from pathlib import Path
import unittest

from .projection_clock_rules import RULES, calculate, published, read


class ClockRulesTest(unittest.TestCase):
    def test_matched_population(self):
        data = published()
        for rule, usable, control, forward in zip(RULES, (11102, 11086, 11112),
                                                  (671, 655, 1104), (818, 824, 149), strict=True):
            r = data[rule]
            self.assertEqual((r['usable'], r['complete'], r['matched']), (usable, 11063, 10542))
            self.assertEqual((r['controls'], r['quiet']), (control, 9385))
            self.assertEqual((r['forward'], r['right'], r['more']), (forward, 9385, 9))

    def test_transitions(self):
        data = published()
        for rule, both, lost, gained, neither in (('nominal', 757, 61, 67, 8500),
                                                  ('receipt', 149, 669, 0, 8567)):
            r = data[rule]
            self.assertEqual((r['both'], r['lost'], r['gained'], r['neither']), (both, lost, gained, neither))
            self.assertEqual(both+lost+gained+neither, r['quiet'])
            self.assertEqual(r['forward']-data['shared']['forward'], gained-lost)

    def test_public_tables(self):
        body = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_CLOCK_RULES.md').read_text(encoding='utf8')
        data = published()
        for rule, name in zip(RULES, ('Estimated age', 'Fixed 500 ms', 'Receipt time'), strict=True):
            r = data[rule]
            for fields in (('usable', 'controls', 'forward', 'right'), ('both', 'lost', 'gained', 'neither')):
                if rule == 'shared' and fields[0] == 'both':
                    continue
                self.assertIn('| '+name+' | '+' | '.join(f'{r[k]:,}' for k in fields)+' |', body)
        r = data['nominal']
        self.assertIn(f"{r['lost']+r['gained']} individual decisions", body)
        self.assertIn(f"{15840-r['complete']:,} windows", body)
        self.assertIn(f"{r['complete']-r['matched']} differed", body)

    def test_manuscript(self):
        root = Path(__file__).resolve().parents[1]/'paper/sections'
        abstract = (root/'abstract.tex').read_text(encoding='utf8')
        body = (root/'results.tex').read_text(encoding='utf8')
        data = published()
        a, b, c = (data[k] for k in RULES)
        self.assertIn("estimated a common report age from analytical stereo projections "
                      "of other aircraft", abstract)
        self.assertIn(f"identical reports in {a['matched']:,} usable windows", body)
        self.assertIn(f"gave {a['controls']}, {b['controls']} and {c['controls']:,} control warnings", body)
        self.assertIn(f"{a['quiet']:,} had quiet controls under all three rules", body)
        self.assertIn(f"counts were {a['forward']}, {b['forward']} and {c['forward']}", body)
        self.assertIn(f"lost {b['lost']} warnings and gained {b['gained']}", body)
        self.assertIn(f"All {a['right']:,} warned for 25~m rightward under every rule", body)

    def test_invalid_frequencies(self):
        rows = read('projection_clock_rules')
        groups = read('projection_clock_direction')
        parent = read('report_projection')
        for bad in (rows[1:], rows+[rows[0]], [{**rows[0], 'same': 1}, *rows[1:]],
                    [{**rows[0], 'control': 2}, *rows[1:]], [{**rows[0], 'windows': 0}, *rows[1:]]):
            with self.assertRaises(ValueError):
                calculate(bad, groups, parent)
        for bad in (groups[:-1], groups+[groups[-1]], [{**groups[0], 'forward': 0}, *groups[1:]]):
            with self.assertRaises(ValueError):
                calculate(rows, bad, parent)
        first = next(r for r in parent if r['clock'] == 'shared' and r['axis'] == 'control'
                     and r['profile'] == 'guarded')
        first['matched_control'] = '0'
        with self.assertRaises(ValueError):
            calculate(rows, groups, parent)
