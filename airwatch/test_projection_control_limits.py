"""Check the threshold grid and the joint control counts using public summaries only."""
from pathlib import Path
import struct
import unittest
import zlib

from . import projection_control_limits as limits
from .projection_control_limits_study import group, unpack


class ControlLimits(unittest.TestCase):
    def setUp(self):
        self.rows = limits.read('projection_common_threshold')
        self.original = limits.read('report_projection')
        self.data = limits.read(limits.TABLE)
        self.transfer = limits.read('projection_common_transfer')
        self.weights = limits.read('projection_common_weight')

    def test_signed_levels_and_coverage(self):
        levels = limits.limits(self.rows, self.original)
        self.assertEqual(levels, {'forward': ([], []), 'behind': ([], []), 'left': ([20, 25, 40], []),
                                  'right': ([20, 25, 40, 60], [])})
        cells = limits.grid(self.rows)
        for m in (-20, 20, -25, 25, -40, 40):
            r = cells['right', m]
            self.assertEqual(r['paired'], r['controls'])
            self.assertEqual([r[k] for k in ('omissions_response_ok', 'omissions_coverage_ok',
                                             'omissions_level_ok')], ['9', '7', '7'])
        self.assertEqual([cells['right', k]['usable'] for k in (-60, 60, -100, 100)],
                         ['10450', '10742', '6425', '7894'])
        forward = cells['along', 25]
        self.assertEqual((forward['warnings'], forward['gained'], forward['cleared']), ('1196', '678', '37'))

    def test_levels_cannot_be_substituted_for_tail_or_gains(self):
        for key, bad in [('through_ok', '1'), ('level_ok', '0'), ('tied', '0'), ('gained', '11102'),
                         ('usable', '15840'), ('coverage_ok', '0')]:
            with self.subTest(key=key):
                rows = limits.read('projection_common_threshold')
                limits.grid(rows)['right', 25][key] = bad
                with self.assertRaises(ValueError):
                    limits.limits(rows, self.original)
        with self.assertRaises(ValueError):
            limits.limits(self.rows+[limits.grid(self.rows)['right', 25]], self.original)

    def test_control_histogram(self):
        tab = limits.pooled(self.data, self.transfer, self.weights)
        text = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_CONTROL_LIMITS.md').read_text(encoding='utf8')
        for rule, expected in [('fixed', [0, 0, 0, 64, 0, 0]), ('original', [32, 20, 5, 5, 2, 0]),
                               ('other_passages', [29, 16, 3, 15, 1, 0])]:
            cells = [tab[rule][i, k] for i in (1, 0) for k in (3, 4, 5)]
            self.assertEqual(cells, expected)
            self.assertIn('| '+' | '.join(map(str, cells))+' |', text)
        h = tab['original']
        # The margins guarantee some overlap but leave the joint count undetermined.
        a = sum(n for (status, k), n in h.items() if status)
        b = h[0, 3]+h[1, 3]
        self.assertEqual((a, b, a+b-64, min(a, b)), (57, 37, 30, 37))

    def test_control_count_faults(self):
        for key, bad in [('panels', '1'), ('panels', '0'), ('passages_passing', '6'), ('pooled_pass', '1')]:
            with self.subTest(key=key):
                data = [dict(r) for r in self.data]
                data[0][key] = bad
                with self.assertRaises(ValueError):
                    limits.pooled(data, self.transfer, self.weights)
        with self.assertRaises(ValueError):
            limits.pooled(self.data+self.data[:1], self.transfer, self.weights)
        row, = [r for r in self.transfer if (r['clock'], r['rule'], r['axis'], r['measure']) ==
                ('shared', 'original', 'control', 'passages_ok')]
        row['sd'] = '0.64'
        with self.assertRaises(ValueError):
            limits.pooled(self.data, self.transfer, self.weights)

    def test_discussion_separates_levels_from_a_lower_limit(self):
        body = (Path(__file__).resolve().parents[1]/'paper/sections/discussion.tex').read_text(encoding='utf8')
        section = body.split(r'\subsection{Limits on a detectable displacement}')[1].split(r'\subsection')[0]
        self.assertIn(r'After inspecting the curves we set exploratory limits of at least two-thirds coverage, '
                      r'at least 90\% warnings in usable shifted windows and at most 5\% in usable controls.', section)
        self.assertIn('maximized total warnings on this sample', section)
        self.assertIn('including existing warnings', section)
        levels = limits.limits(self.rows, self.original)
        common = levels['left'][0]
        self.assertEqual(levels['right'][0], common+[60])
        self.assertFalse(levels['forward'][0] or levels['behind'][0])
        self.assertFalse(any(through for _, through in levels.values()))
        cells = limits.grid(self.rows)
        for m in (-100, 100):
            self.assertEqual(cells['right', m]['coverage_ok'], '0')
        a, b, c = common
        self.assertIn(f'Only {a}, {b} and {c}~m to either side and 60~m rightward qualified. '
                      'At 100~m both sides lacked sufficient coverage, precluding a minimum valid through 100~m.',
                      section)
        tab = limits.pooled(self.data, self.transfer, self.weights)['original']
        passed = sum(n for (status, _), n in tab.items() if status)
        passages = int(self.original[0]['passages'])
        self.assertEqual(passages, 9)
        self.assertIn(rf'At this cutoff {passed} of {sum(tab.values())} repeats met the pooled 5\% limit. '
                      f'In {tab[1, passages-6]} of those {passed}, six of nine passages exceeded it.', section)

    def test_pooling_and_original_exclusion(self):
        # First entry is the excluded calibration panel. Six small groups exceed 5%.
        groups = {j: [(1, 1)]+[(100, 4) if j < 3 else (10, 1)]*64 for j in range(9)}
        self.assertEqual(group(groups), {(1, 3): 64})  # exactly 18 of 360
        groups[0][1] = (100, 5)
        self.assertEqual(group(groups), {(1, 3): 63, (0, 3): 1})
        groups[1][2] = (0, 0)
        with self.assertRaises(ValueError):
            group(groups)

    def test_storage_order_and_code_check(self):
        size = 3*3*65
        code = zlib.compress(bytes([0, 1, 2])*96*size)
        data = struct.pack('<6h', 192, 96, 0, 0, 0, 0)*size
        expected = [(j, k, (192, 96)) for j in range(3) for k in range(65)]
        self.assertEqual(list(unpack(code, zlib.compress(data))), expected)
        with self.assertRaises(ValueError):
            list(unpack(code, zlib.compress(b'\0'+data[1:])))


if __name__ == '__main__':
    unittest.main()
