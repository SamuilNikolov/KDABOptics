"""Validate the timing and information used for follow-up after a warning."""
from itertools import product
import unittest

from .projection_vector_followup import DELAYS, SIGNS, Check, evaluate, verify_timing


class FollowUp(unittest.TestCase):
    def test_first_warnings_can_match_despite_later_quiet_windows(self):
        for suffix in 'SX':
            verify_timing('QW'+suffix, 'WW'+suffix, 'WQ'+suffix)
            self.assertEqual(evaluate('QW'+suffix, 'RBB', 4), Check('updated', 'B', True, 'multiple'))
        for code in ('QWW', 'WWX', 'WSW', 'QQQ'):
            with self.assertRaises(ValueError):
                verify_timing('WQQ', 'WWW', code)

    def test_all_window_histories(self):
        for windows in product('XSQW', repeat=3):
            s = ''.join(windows)
            triggers = [i for i, w in enumerate(s) if w in 'QW']
            start = triggers[0] if triggers else 3
            path = '-'*start+'B'*(3-start)
            for j, delay in enumerate(DELAYS):
                v = evaluate(s, path, delay)
                i = start+j
                if i > 2:
                    self.assertEqual(v, Check('past_end' if triggers else 'no_trigger'))
                    continue
                self.assertEqual(v.control, any(s[t] == 'W' for t in range(i+1)))
                self.assertEqual(v.pairs, dict(X='none', S='one', Q='multiple', W='multiple')[s[i]])
                self.assertEqual(v.state, 'held' if s[i] == 'X' else 'updated')
                self.assertEqual(v.sign, 'B')

    def test_no_future_information(self):
        for window, outcome in product('XSQW', SIGNS):
            self.assertEqual(evaluate('QQ'+window, 'BL'+outcome, 0), Check('updated', 'B', False, 'multiple'))
            self.assertEqual(evaluate('QQ'+window, 'BL'+outcome, 4), Check('updated', 'L', False, 'multiple'))
            self.assertEqual(evaluate('SW'+window, '-R'+outcome, 0), Check('updated', 'R', True, 'multiple'))

    def test_single_pair_gap_rank_and_horizon(self):
        self.assertEqual(evaluate('QXS', 'LLB', 4), Check('held', 'L', False, 'none'))
        self.assertEqual(evaluate('QXS', 'LLB', 8), Check('updated', 'B', False, 'one'))
        self.assertEqual(evaluate('WXX', 'UUU', 8), Check('unavailable', 'U', True, 'none'))
        self.assertEqual(evaluate('XQS', '-UB', 0), Check('unavailable', 'U', False, 'multiple'))
        self.assertEqual(evaluate('XQS', '-UB', 4), Check('updated', 'B', False, 'one'))
        self.assertEqual(evaluate('XQS', '-UB', 8), Check('past_end'))

    def test_invalid_prefix(self):
        for c, signs, delay in [('QXX', 'BBR', 8), ('XSW', 'B-B', 8), ('XSS', '--B', 4),
                                ('Q?W', 'BBR', 4), ('SQQ', '---', 4), ('QQQ', 'BBZ', 8),
                                ('QQQ', 'BBB', 2), ('QQQ', 'BBB', False), ('QQ', 'BB', 0)]:
            with self.assertRaises(ValueError):
                evaluate(c, signs, delay)


if __name__ == '__main__':
    unittest.main()
