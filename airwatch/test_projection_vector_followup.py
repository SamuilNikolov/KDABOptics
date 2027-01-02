"""Validate the timing and information used for follow-up after a warning."""
from itertools import product
from pathlib import Path
import unittest

from .projection_vector_followup import (DELAYS, SIGNS, TABLE, Check, evaluate, lines, observations,
                                         read, sensitivity, summarize, verify_timing)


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


class PublicFollowUp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read(TABLE)
        cls.data = summarize(cls.rows)
        cls.text = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_VECTOR_FOLLOWUP.md').read_text(
            encoding='utf8')

    def test_published_tables(self):
        rows = [r for r in self.text.splitlines() if r.startswith('| ') and r.split('|')[1].strip()
                not in ('Delay (s)', 'Passage')]
        self.assertEqual(rows, list(lines(self.data)))
        self.assertEqual(len(self.rows), 355)
        total, groups = self.data
        self.assertEqual(sum(c['due'] for c in total.values()), 11446)
        for key, expected in [('updated', (3839, 3826, 3657)), ('both', (1269, 2494, 3208)),
                              ('held', (0, 13, 111)), ('past_end', (0, 0, 71)),
                              ('unavailable', (0, 0, 0)), ('control_due', (250, 407, 586)),
                              ('control', (250, 407, 566)), ('control_both', (60, 198, 440))]:
            self.assertEqual(tuple(total[d][key] for d in DELAYS), expected)
        for d in DELAYS:
            c = total[d]
            self.assertEqual(c['n'], 5280)
            self.assertEqual(c['no_trigger'], 1441)
            self.assertEqual(c['both'], c['both', 'one']+c['both', 'multiple'])
            self.assertEqual(c['both']-total[0]['both'], c['gain']-c['loss']-c['lost_coverage'])
            self.assertEqual(c['updated'], sum(g[d]['updated'] for g in groups))
            self.assertEqual(c['new_fit'], 0)
        a = total[8]
        self.assertEqual((a['both']-a['control_both'], a['updated']-a['control']), (2768, 3091))
        for value in (a['both', 'one']+a['both', 'multiple']+a['held_both'], a['both', 'multiple']):
            self.assertIn(f"{100*value/a['n']:.2f}%", self.text)

    def test_fixed_denominator_and_omissions(self):
        *rates, count = sensitivity(self.data[1])
        self.assertEqual(count, 9)
        self.assertEqual([round(float(x), 2) for x in rates], [36.72, 33.46, 32.38, 39.33])
        for x in rates:
            self.assertIn(f'{float(x):.2f}', self.text)

    def test_held_versus_changed(self):
        hist = dict(observations('QXS', 'BBR'))
        self.assertEqual(hist[4]['lost_coverage'], 1)
        self.assertEqual(hist[4]['loss'], 0)
        self.assertEqual(hist[8]['loss'], 1)
        self.assertEqual(hist[8]['lost_coverage'], 0)
        hist = dict(observations('SQW', '-UB'))
        self.assertEqual(hist[4]['new_both'], 1)
        self.assertEqual(hist[4]['gain'], 0)
        self.assertEqual(hist[8]['past_end'], 1)
        self.assertEqual(hist[8]['control'], 0)

    def test_reject_inconsistent_histories(self):
        for rows in (self.rows[:-1], self.rows*2):
            with self.assertRaises(ValueError):
                summarize(rows)
        for field, value in (('row', '10'), ('control', 'XWQ'), ('course', 'RBB'),
                             ('left', 'WQW'), ('left', 'QWW'), ('encounters', '0')):
            with self.subTest(field=field), self.assertRaises(ValueError):
                summarize([dict(self.rows[0], **{field: value}), *self.rows[1:]])
        with self.assertRaises(ValueError):
            summarize([dict(r, left=r['left'].replace('Q', 'W')) for r in self.rows])


if __name__ == '__main__':
    unittest.main()
