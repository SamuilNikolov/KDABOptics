"""Direct checks of exposure indexing, joint support and warning persistence."""
from itertools import combinations
import unittest

from .projection_omit_all import TABLE, choose, expand, read, reason, residual, summarize


class JointOmissionTests(unittest.TestCase):
    def test_exact_time_and_ties(self):
        for size in range(7):
            for frames in combinations(range(85, 91), size):
                for ms in range(0, 301, 25):
                    errors = [(abs(1000*s - 30*(3000-ms)), s) for s in frames]
                    expected = min((pair for pair in errors if pair[0] <= 1500), default=(0, -1))[1]
                    self.assertEqual(choose(frames, 3, ms), expected)
        self.assertEqual(choose([59], 3, 1000), -1)
        self.assertEqual(choose([91], 3, 0), -1)

    def test_projection(self):
        c = dict(enu=[1, 2, 3], forward=[1, 0, 0], right=[0, 1, 0], up=[0, 0, 1],
                 f_px=1000, projection=1, height=720, cx=639.5, cy=639.5)
        self.assertEqual(residual(c, 1280, (1001, 12, 8), (639.5, 359.5)), (10, -5))
        for point in [(0, 2, 3), (2, 3, 3), (2, 2, 4)]:
            with self.assertRaises(ValueError):
                residual(c, 1280, point, (0, 0))

    def test_priority_and_contributor_counts(self):
        for pool, repeats in [('equal', 4), ('three', 1)]:
            key = pool, 'QWW', 'identical', 'QWW', 'identical', 'QWW'
            self.assertEqual(len(expand(key)), 4)
            self.assertEqual(sum(r[0] == 'unchanged' for r in expand(key)), repeats)
            self.assertEqual(reason(key, 1), 'persistent' if pool == 'equal' else 'missing_age')
        for support, after, status in [('lost', '---', 'unavailable'),
                                       ('different_reports', 'WWW', 'changed_reports'),
                                       ('different_frames', 'WQW', 'control_warning'),
                                       ('different_frames', 'QQW', 'quiet'),
                                       ('identical', 'QWW', 'persistent')]:
            key = 'split', 'QWW', support, after, 'identical', 'QWW'
            self.assertEqual(reason(key, 1), status)
            self.assertEqual(reason(key, 0), 'no_event')

    def test_public_partition(self):
        c = summarize(read(TABLE))
        self.assertEqual((c['common'], c['common_quiet']), (10223, 9530))
        self.assertEqual([c[k+'_forward'] for k in ('lower', 'original', 'upper')], [741, 845, 956])
        self.assertEqual([c[k+'_right'] for k in ('lower', 'original', 'upper')], [9530]*3)
        stages = ['missing_age', 'unavailable', 'changed_reports', 'control_warning', 'quiet', 'persistent']
        for arm, expected in [('forward', [56, 0, 2, 17, 104, 741]), ('right', [594, 23, 168, 31, 0, 9530]),
                              ('control', [57, 1, 36, 0, 22, 640])]:
            self.assertEqual([c[arm+'_'+stage] for stage in stages], expected)
            self.assertEqual(sum(expected), c[arm])

    def test_reject_unmatched_transitions(self):
        rows = read(TABLE)
        for group in (rows[1:], rows+rows[:1], [dict(rows[0], lower='WWW')]+rows[1:],
                      [dict(rows[0], windows=1)]+rows[1:]):
            with self.assertRaises(ValueError):
                summarize(group)


if __name__ == '__main__':
    unittest.main()
