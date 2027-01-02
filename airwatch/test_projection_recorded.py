"""Verify the exposure restriction and distinguish lost support from a changed decision."""
from itertools import product
import unittest

from .projection_recorded import TABLE, decision, indicators, read, summarize


class RecordedFrameTest(unittest.TestCase):
    def setUp(self):
        self.rows = read(TABLE)

    def test_decision(self):
        self.assertEqual(decision([]), '-')
        self.assertEqual(decision([(50, 0)]), '-')
        self.assertEqual(decision([(6, 8), (0, 0)]), 'W')
        self.assertEqual(decision([(6, 7.999), (0, 0)]), 'Q')
        self.assertEqual(decision([(6, 8), (-6, -8)]), 'Q')
        self.assertEqual(decision([(5, 0), (5, 0), (-4, 0)]), 'Q')
        with self.assertRaises(ValueError):
            decision([(5, 0), (float('nan'), 0)])

    def test_joint_states(self):
        for state in product('QW', repeat=3):
            c = indicators(''.join(state))
            self.assertEqual(c['control']+c['quiet'], 1)
            for k, axis in enumerate(('forward', 'right'), 1):
                self.assertEqual(c[axis], int(state[k] == 'W'))
                self.assertEqual(c[axis]-c['control'], c[axis+'_gain']-c[axis+'_loss'])
        self.assertFalse(indicators('---'))
        for invalid in ('Q-W', 'NNN', '', 'WQWW'):
            with self.assertRaises(ValueError):
                indicators(invalid)

    def test_membership_and_disappearance(self):
        groups, totals = summarize(self.rows)
        self.assertEqual([g['windows'] for g in groups.values()], [4738, 10902, 47, 153])
        dropped = groups['dropped']
        self.assertEqual((dropped['original_pairs'], dropped['retained_pairs']), (120, 45))
        self.assertEqual((dropped['original_control'], dropped['original_forward_gain'],
                          dropped['original_right_gain']), (3, 0, 44))
        self.assertEqual(totals['original_pairs']-totals['retained_pairs'], 240)
        self.assertEqual(totals['retained_usable'], 11055)

    def test_common_windows(self):
        groups, c = summarize(self.rows)
        changed = groups['rescored']
        self.assertEqual((changed['changed_decisions'], changed['added_control'], changed['added_forward']),
                         (2, 2, 1))
        self.assertEqual((changed['removed_control'], changed['removed_forward'], changed['removed_right']),
                         (0, 0, 0))
        self.assertEqual((changed['removed_forward_gain'], changed['removed_right_gain']), (1, 2))
        self.assertEqual([c['retained_'+k] for k in ('control', 'forward', 'right', 'forward_gain',
                                                       'forward_loss', 'right_gain', 'right_loss')],
                         [755, 1624, 11055, 919, 50, 10300, 0])
        transitions = [(r['original'], r['retained'], int(r['windows'])) for r in self.rows
                       if r['retained'] != '---' and r['original'] != r['retained']]
        self.assertCountEqual(transitions, [('QQW', 'WWW', 1), ('QWW', 'WWW', 1)])

    def test_reject_inconsistent_histogram(self):
        for rows in (self.rows[:-1], self.rows+self.rows[:1]):
            with self.assertRaises(ValueError):
                summarize(rows)
        i = next(i for i, r in enumerate(self.rows) if r['original_pairs'] == r['retained_pairs'] == '3')
        for change in (dict(retained='---'), dict(original='-QW'), dict(windows=0),
                       dict(retained_pairs=4), dict(retained='WWW'), dict(extra=1)):
            rows = self.rows.copy()
            rows[i] = dict(rows[i], **change)
            with self.assertRaises(ValueError):
                summarize(rows)


if __name__ == '__main__':
    unittest.main()
