"""Verify sign and decision counts without private observations or numerical packages."""
from pathlib import Path
import unittest

from .projection_vector_sign import FILES, PAIRED, calculate, paired, published, read


class EncounterSign(unittest.TestCase):
    def test_direction_in_manuscript(self):
        root = Path(__file__).resolve().parents[1]/'paper'
        data = published()
        p = paired(read(PAIRED), data)
        abstract = (root/'sections/abstract.tex').read_text(encoding='utf8')
        self.assertIn(f"{data['right', 25]['quiet']:,} complete three-window encounters with quiet controls, "
                      f"{p['n']} acquired warnings under both shifts", abstract)
        self.assertIn(f"At 14~s the counts were {p['forward']} and {p['right']}", abstract)
        methods = (root/'sections/statistics.tex').read_text(encoding='utf8')
        results = (root/'sections/results.tex').read_text(encoding='utf8')
        outline = (root/'outline.tex').read_text(encoding='utf8')
        self.assertIn("A positive dot product with its shift gave the correct sign", methods)
        self.assertIn(f"{p['n']} encounters with new warnings under both shifts", results)
        self.assertIn(f"{p['forward']} forward and {p['right']} rightward", results)
        self.assertIn(f"both signs in {p['both']} encounters, the rightward sign alone in "
                      f"{p['only_right']} and the forward sign alone in {p['only_forward']}", results)
        self.assertIn("It missed both in one", results)
        self.assertIn(f"Correct sign at 14~s in the same {p['n']} encounters that warned under both shifts "
                      f"& {p['forward']} & {p['right']}", outline)

    def test_identical_warned_encounters(self):
        data, rows = published(), read(PAIRED)
        p = paired(rows, data)
        self.assertEqual(p, dict(n=498, forward=368, right=459, both=330, only_forward=38,
                                 only_right=129, neither=1))
        self.assertEqual(p['right']-p['forward'], p['only_right']-p['only_forward'])
        text = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_SIGN.md').read_text(encoding='utf8')
        self.assertIn(f"{p['both']} encounters, for the rightward shift alone in {p['only_right']}, "
                      f"for the forward shift alone in {p['only_forward']}", text)
        for bad in (rows[1:], rows+[rows[0]], [dict(rows[0], encounters=101)]+rows[1:]):
            with self.assertRaises(ValueError):
                paired(bad, data)
        data['right', 25]['new'] -= 1
        with self.assertRaises(ValueError):
            paired(rows, data)

    def test_denominators(self):
        data = published()
        for key, new, correct, pooled, both, both_quiet, both_new, groups in (
                (('along', 25), 498, 368, 2100, 653, 566, 107, 9),
                (('along', -25), 433, 288, 1998, 653, 566, 98, 8),
                (('right', 25), 2971, 2809, 3259, 3105, 2680, 2680, 9),
                (('right', -25), 2971, 2842, 3291, 3105, 2680, 2680, 9)):
            row = data[key]
            self.assertEqual((row['complete'], row['quiet']), (3445, 2971))
            self.assertEqual((row['new'], row['correct_new'], row['correct']), (new, correct, pooled))
            self.assertEqual((row['both'], row['both_quiet'], row['both_new']), (both, both_quiet, both_new))
            self.assertEqual(row['contributing'], groups)
            self.assertLessEqual(both_new, correct)
            self.assertLessEqual(correct, new)
            self.assertLessEqual(row['low'], correct/new)
            self.assertGreaterEqual(row['high'], correct/new)

    def test_document(self):
        text = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_SIGN.md').read_text(encoding='utf8')
        for r in published().values():
            rate = 100*r['correct_new']/r['new']
            self.assertIn(f"| {r['new']:,} | {r['correct_new']:,} | {rate:.2f}% | {r['contributing']} "
                          f"| {100*r['low']:.2f}–{100*r['high']:.2f}% |", text)
            self.assertIn(f"{r['both']:,} of {r['complete']:,}", text)

    def test_impossible_or_incomplete_histogram(self):
        rows, groups = map(read, FILES)
        enc = read('projection_encounter')
        fits = [r for r in read('projection_vector') if r['fit'] == 'encounters']
        for bad in (rows[1:], rows+[rows[0]], [dict(rows[0], encounters=1)]+rows[1:]):
            with self.assertRaises(ValueError):
                calculate(bad, groups, enc, fits)
        for bad in (groups[:-1], [dict(groups[0], correct=999)]+groups[1:],
                    [dict(groups[0], multiplicity=2)]+groups[1:]):
            with self.assertRaises(ValueError):
                calculate(rows, bad, enc, fits)

    def test_inconsistent_archive_total(self):
        rows, groups = map(read, FILES)
        fits = [r for r in read('projection_vector') if r['fit'] == 'encounters']
        item = next(r for r in fits if (r['profile'], r['clock'], r['axis'], r['shift_m'])
                    == ('guarded', 'shared', 'along', '25'))
        item['correct_half'] = str(int(item['correct_half'])-1)
        with self.assertRaises(ValueError):
            calculate(rows, groups, read('projection_encounter'), fits)
