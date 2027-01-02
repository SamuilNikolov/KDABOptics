"""Verify paired timing comparisons with nominal and report-specific references."""
from itertools import product
import unittest

from .projection_omit_nearest import TABLE, classify, closer, distance, ordered, read, rear_counts, summarize


class NearestOmissionTests(unittest.TestCase):
    def setUp(self):
        self.rows = read(TABLE)
        self.key = 'split', 'QQW', 'different_frames', 'QQW', 'different_frames', 'QWW'
        self.low = [77, 107, -1, -1]
        self.high = [74, 104, -1, -1]
        self.frames = [[76, 106, -1, -1], self.low, self.high]

    def test_nominal_versus_actual(self):
        # 425 and 525 ms. The latter is closer to 500 ms, but positive epoch jitter
        # can make the later exposures closer to the simulated measurement epochs.
        for dt, answer in ((.04, 'lower'), (1/60, 'tie'), (0, 'upper')):
            epochs = [2.5+dt, 3.5+dt, 4.5, 5.5]
            self.assertEqual(classify(self.key, -25, 50, self.frames, epochs), ('upper', answer))
        for e, h in product(range(-175, 176, 25), range(25, 151, 25)):
            self.assertEqual(closer(abs(e-h)/1000, abs(e+h)/1000),
                             'lower' if e > 0 else 'upper' if e < 0 else 'tie')
        self.assertEqual(closer(.01, .01+1e-11), 'tie')
        self.assertEqual(closer(.01, .01+1e-9), 'lower')

    def test_absolute_errors_and_membership(self):
        epochs = [2.5, 3.5, 4.5, 5.5]
        mask, error = distance([76, 104, -1, -1], epochs)
        self.assertEqual(mask, (0, 1))
        self.assertAlmostEqual(error, 1/30)
        with self.assertRaises(ValueError):
            classify(self.key, 25, 25, [self.low, self.high, [74, -1, 134, -1]], epochs)
        with self.assertRaises(ValueError):
            distance([75, -1, -1, -1], epochs)
        self.assertEqual(classify(('three', *self.key[1:]), 0, 0, [], []), ('excluded', 'excluded'))

    def test_crossed_references(self):
        totals, groups, cross = summarize(self.rows)
        self.assertEqual(totals['excluded'], 5617)
        self.assertEqual([totals[k+'_control'] for k in ('lower', 'original', 'upper')], [668, 662, 665])
        self.assertEqual((totals['upper_only_forward'], totals['lower_only_forward']), (215, 0))
        order = ['lower', 'tie', 'upper']
        self.assertEqual([[cross[a, b] for b in order] for a in order],
                         [[2512, 0, 3], [299, 0, 118], [164, 31, 4501]])
        for key, counts in [('nominal', [7211, 451, 472, 6723, 600, 538, 126, 64]),
                            ('exposure', [7597, 471, 492, 7089, 643, 606, 126, 89])]:
            c = ordered(groups[key])
            self.assertEqual([c[k] for k in ('common', 'closer_control', 'farther_control',
                             'common_quiet', 'closer_forward', 'farther_forward',
                             'closer_only_forward', 'farther_only_forward')], counts)
            self.assertEqual((c['closer_only_control'], c['farther_only_control']), (16, 37))
            self.assertEqual(groups[key]['same']['common'], 2595)
        self.assertEqual(groups['nominal']['tie']['upper_only_forward'], 25)
        self.assertEqual(groups['exposure']['tie']['common_quiet'], 31)

    def test_corruption(self):
        for rows in (self.rows[1:], self.rows+self.rows[:1], [dict(self.rows[0], windows=1)]+self.rows[1:]):
            with self.assertRaises(ValueError):
                summarize(rows)
        for before, after in [('lower', 'excluded'), ('excluded', 'tie'), ('same', 'upper'), ('tie', 'invalid')]:
            rows = [r.copy() for r in self.rows]
            next(r for r in rows if r['nominal'] == before)['nominal'] = after
            with self.assertRaises(ValueError):
                summarize(rows)

    def test_reverse_direction(self):
        counts = rear_counts(self.rows)
        self.assertEqual([counts[k] for k in ('matched', 'original', 'displaced', 'gain', 'loss', 'both')],
                         [11102, 756, 1512, 809, 53, 703])
        totals, groups, _ = summarize(self.rows)
        self.assertEqual(totals['both_change'], 11)
        for arm, expected in [('rear', dict(QQQ=8700, WQQ=86, WWQ=58, WWW=686)),
                              ('forward', dict(QQQ=8574, QQW=111, QWW=104, WWW=741))]:
            prefix = 'pattern_'+arm+'_'
            self.assertEqual({k[len(prefix):]: n for k, n in totals.items() if k.startswith(prefix)}, expected)
            self.assertEqual(sum(expected.values()), totals['common_quiet'])
        for rule, expected in [('nominal', [459, 525, 33, 99]), ('exposure', [487, 539, 46, 98])]:
            c = ordered(groups[rule])
            self.assertEqual([c[k] for k in ('closer_rear', 'farther_rear', 'closer_only_rear',
                                             'farther_only_rear')], expected)

    def test_reject_rear_inconsistency(self):
        for a, b in [('---', 'W--'), ('WWW', 'QQQ'), ('QQQ', 'QWQ'), ('QQQ', 'QQ')]:
            rows = [r.copy() for r in self.rows]
            row = next(r for r in rows if r['rear'] == a and r['pool'] == 'equal')
            row['rear'] = b
            with self.assertRaises(ValueError):
                summarize(rows)
