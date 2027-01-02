"""Reconcile the direction experiment with the original reports and passage counts."""
from copy import deepcopy
from fractions import Fraction
import math
import unittest

from . import projection_course as course


class RotationTests(unittest.TestCase):
    def setUp(self):
        self.rows = course.read(course.TABLE)
        self.groups = course.read(course.GROUPS)

    def test_clockwise_rotation(self):
        self.assertEqual(course.ANGLES, (-10, -5, -2, -1, 0, 1, 2, 5, 10))
        for angle in course.ANGLES:
            (x, y), (a, b) = course.rotation(angle)
            self.assertAlmostEqual(x*x+y*y, 1)
            self.assertAlmostEqual(a*a+b*b, 1)
            self.assertAlmostEqual(x*a+y*b, 0)
            self.assertAlmostEqual(x*b-y*a, 1)
            # True course north. East is the second coordinate in this basis.
            self.assertAlmostEqual(math.degrees(math.atan2(y, x)), angle)
            self.assertAlmostEqual(math.degrees(math.atan2(b, a)), 90+angle)
        self.assertAlmostEqual(25*course.rotation(5)[0][1], 2.17889356869)

    def test_membership_even_when_counts_match(self):
        for a in range(16):
            for b in range(16):
                result = course.states(a, b, True)
                self.assertEqual(result in 'W-', a == b)
                self.assertEqual(result == 'W', a == b and a.bit_count() >= 2)
                self.assertEqual(result == 'M', a != b and min(a.bit_count(), b.bit_count()) >= 2)
                self.assertEqual(result == 'L', b.bit_count() < 2 <= a.bit_count())
                self.assertEqual(result == 'U', a.bit_count() < 2 <= b.bit_count())
        self.assertFalse(course.common('Q', 'WWM', 'WWW'))
        self.assertFalse(course.common('W', 'WWW', 'QQL'))

    def test_sets_on_quiet_controls(self):
        totals, cells = course.summarize(self.rows, self.groups)
        self.assertEqual(totals, dict(scheduled=15840, matched=11102, quiet=10346, control_warned=756,
                                     forward_always=59, forward_ever=3474, right_always=10346, right_ever=10346))
        self.assertEqual([cells[a]['forward'] for a in course.ANGLES],
                         [863, 580, 697, 796, 920, 1082, 1265, 1835, 2681])
        self.assertEqual(sum(sum(c[k+'_'+s] for s in 'MLUX' for k in course.NAMES)
                             for c in cells.values()), 0)
        for arm in course.NAMES:
            positive = [set() for _ in course.ANGLES]
            cursor = 0
            for row in self.rows:
                if row['control'] != 'Q':
                    continue
                end = cursor+int(row['windows'])
                for j, flag in enumerate(row[arm]):
                    if flag == 'W':
                        positive[j].update(range(cursor, end))
                cursor = end
            self.assertEqual(cursor, totals['quiet'])
            self.assertEqual(len(set.union(*positive)), totals[arm+'_ever'])
            self.assertEqual(len(set.intersection(*positive)), totals[arm+'_always'])
            original = positive[4]
            for angle, flags in zip(course.ANGLES, positive, strict=True):
                cell = cells[angle]
                self.assertEqual(cell[arm+'_lost'], len(original-flags))
                self.assertEqual(cell[arm+'_added'], len(flags-original))
                self.assertEqual(cell[arm+'_retained'], len(flags & original))

    def test_public_table_and_weighting(self):
        totals, cells = course.summarize(self.rows, self.groups)
        doc = (course.ROOT.parent/'PROJECTION_COURSE.md').read_text(encoding='utf-8')
        section = doc.split('## Which windows changed', 1)[1].split('\n## ', 1)[0]
        lines = [line for line in section.splitlines() if line.startswith('| ')][1:]
        self.assertEqual(len(lines), 9)
        for angle, line in zip(course.ANGLES, lines, strict=True):
            cell = cells[angle]
            block = [(int(g['scheduled']), int(g['right'])-int(g['forward'])) for g in self.groups
                     if int(g['degrees']) == angle]
            self.assertTrue(all(d > 0 for n, d in block))
            self.assertEqual(cell['positive'], 9)
            gap = sum(d for _, d in block)
            self.assertEqual(cell['equal_pp'], sum(Fraction(100*d, 9*n) for n, d in block))
            self.assertEqual(cell['quiet_pp'], Fraction(100*gap, totals['quiet']))
            self.assertEqual(cell['scheduled_pp'], Fraction(100*gap, totals['scheduled']))
            leave = []
            for j in range(len(block)):
                n, d = map(sum, zip(*(block[:j]+block[j+1:])))
                leave.append(Fraction(100*d, n))
            self.assertEqual((cell['omit_min'], cell['omit_max']), (min(leave), max(leave)))
            numbers = [float(x.strip().replace('−', '-').replace(',', '')) for x in line.strip('|').split('|')]
            expected = [angle]+[cell[k] for k in ('forward', 'forward_retained', 'forward_lost', 'forward_added')]
            expected += [round(float(cell[k]), 2) for k in
                         ('scheduled_pp', 'quiet_pp', 'equal_pp', 'omit_min', 'omit_max')]
            self.assertEqual(numbers, expected)

    def test_nested_angles_from_sets(self):
        study = course.nested(self.rows)
        doc = (course.ROOT.parent/'PROJECTION_COURSE.md').read_text(encoding='utf-8')
        section = doc.split('## How much rotation', 1)[1].split('\n## ', 1)[0]
        lines = [line for line in section.splitlines() if line.startswith('| ')][1:]
        for arm in course.NAMES:
            flags = [r[arm] for r in self.rows if r['control'] == 'Q' for _ in range(int(r['windows']))]
            positives = [{j for j, v in enumerate(flags) if v[i] == 'W'} for i in range(9)]
            keep = positives[4]
            for k, (line, angle) in enumerate(zip(lines, [1, 2, 5, 10], strict=True), 1):
                cell = study[arm][angle]
                grid = positives[4-k:5+k]
                left, right = grid[0], grid[-1]
                joint = positives[4] & left & right
                all_samples = set.intersection(*grid)
                any_sample = set.union(*grid)
                self.assertEqual(cell['endpoint_excess'], len(joint-all_samples))
                self.assertEqual(cell['throughout'], len(all_samples))
                self.assertEqual(cell['first_loss'], len(keep-all_samples))
                self.assertEqual(cell['interior_only'], len(any_sample-left-right))
                self.assertEqual(cell['any'], len(any_sample))
                if arm == 'forward':
                    numbers = [int(x.replace(',', '')) for x in line.strip('|').split('|')]
                    self.assertEqual(numbers, [angle, len(joint), len(all_samples), len(keep-all_samples),
                                               len(joint-all_samples), len(any_sample)])
                else:
                    self.assertEqual(len(all_samples), 10346)
                keep = all_samples
        outer = study['forward'][10]
        self.assertEqual((outer['negative_return'], outer['positive_return']), (1, 2))
        self.assertEqual(outer['endpoint_excess'], 3)

    def test_reject_inconsistent_totals_and_corrupt_masks(self):
        for key, bad in [('control', 'Q'), ('windows', '4449'), ('pairs', '1'), ('forward', '----Q----'),
                         ('right', '----$----')]:
            rows = deepcopy(self.rows)
            rows[0][key] = bad
            with self.assertRaises(ValueError):
                course.summarize(rows, self.groups)
        for rows, groups in [(self.rows[1:], self.groups), (self.rows*2, self.groups),
                             (self.rows, self.groups[:-1]), (self.rows, self.groups*2)]:
            with self.assertRaises(ValueError):
                course.summarize(rows, groups)
        self.groups[0]['forward'] = str(int(self.groups[0]['forward'])+1)
        with self.assertRaises(ValueError):
            course.summarize(self.rows, self.groups)
