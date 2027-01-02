"""Constructed timing and decision records. No field estimates."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import product
from pathlib import Path
import unittest

from .rooftop_paired import CATEGORIES, classify, compare, load, main, summarize


EXAMPLES = Path(__file__).resolve().parents[1]/'docs/examples'
FILES = tuple(EXAMPLES/('synthetic_'+s+'.json') for s in (
    'rooftop_v2', 'timing_sources', 'rooftop_paired'))


def pair(c=0, f=0, x=None, y=None):
    return dict(control=dict(mask=c, score=x), forward=dict(mask=f, score=y))


class PairedAuditTests(unittest.TestCase):
    def setUp(self):
        self.data, self.sources, self.outcomes = map(load, FILES)
        self.s = self.data['segments'][0]
        self.e = self.s['encounters'][0]
        self.record = self.outcomes['entries'][0]

    def audit(self):
        return compare(self.data, self.sources, self.outcomes)['paired']

    def test_all_categories(self):
        for expected, args in zip(CATEGORIES, [(), (3, 0, 5), (1, 15, None, 1), (3, 5, 1, 5),
                                               (9, 9, 0, 1), (3, 3, 4.999, 5),
                                               (6, 6, 5, 0), (12, 12, 5, 5)], strict=True):
            result = classify(pair(*args), 15)
            self.assertEqual(result[expected], 1)
            self.assertEqual(sum(result[k] for k in CATEGORIES), 1)
        for args in [(1, 0, 2), (3, 0), (True, 1), (16, 0), (3, 0, -1), (3, 0, float('nan'))]:
            with self.assertRaises(ValueError):
                classify(pair(*args), 15)

    def test_one_gain_one_loss_and_different_reports(self):
        before = deepcopy((self.data, self.sources, self.outcomes))
        result = self.audit()['development']
        self.assertEqual(before, (self.data, self.sources, self.outcomes))
        self.assertEqual(result['by_matched_windows'], [0, 0, 1, 0])
        counts = result['counts']
        self.assertEqual([counts[k] for k in ('gain', 'loss', 'different_reports')], [1, 1, 1])
        self.assertEqual(counts['control_warnings'], 1)
        self.assertEqual(counts['forward_warnings'], 2)
        self.assertEqual(result['warning_balance'], dict(raw_change=1, matched_change=0,
                         unmatched_change=1, unmatched_original=0, unmatched_displaced=1,
                         changed_original=0, changed_displaced=1))
        self.assertEqual(result['gain_pct_matched_quiet'], 100)
        self.assertAlmostEqual(result['gain_pct_scheduled']['pooled'], 100/3)

    def test_repeated_flight_and_unequal_sessions(self):
        def add(flight, recording):
            self.outcomes['entries'].append(dict(flight=flight, recording=recording, windows=[pair()]*3))

        for camera in ('second', 'third'):
            self.data['segments'].append(dict(deepcopy(self.s), recording=camera))
            self.outcomes['entries'].append(dict(deepcopy(self.record), recording=camera))
        later = dict(deepcopy(self.s), session='later', recording='fourth')
        later['encounters'][0].update(flight='new', aircraft=None, updates=[])
        self.data['segments'].append(later)
        add('new', 'fourth')
        self.s['encounters'].append(dict(self.e, flight='missing', aircraft=None, link='unlinked'))
        add('missing', self.s['recording'])
        self.s['encounters'].append(dict(self.e, flight='radio', link='radio_only', entry_us=None))
        result = self.audit()['development']
        self.assertEqual(result['scheduled'], 15)
        self.assertEqual(result['radio_only'], 1)
        self.assertEqual(result['flights'], 3)
        self.assertEqual(result['by_matched_windows'], [2, 0, 3, 0])
        pct = result['gain_pct_scheduled']
        self.assertEqual(pct['pooled'], 20)
        self.assertAlmostEqual(pct['equal_flight'], 100/9)
        self.assertEqual(pct['equal_session'], 12.5)

    def test_missing_and_duplicate_entries(self):
        self.outcomes['entries'] = []
        with self.assertRaises((KeyError, ValueError)):
            self.audit()
        self.outcomes['entries'] = [self.record]*2
        with self.assertRaises(ValueError):
            self.audit()

    def test_unresolved_or_uncalibrated(self):
        for field in ('ambiguous', 'unlinked'):
            self.e['link'] = field
            with self.assertRaises(ValueError):
                self.audit()
        self.e['link'] = 'independent'
        self.s['geometry'] = None
        with self.assertRaises(ValueError):
            self.audit()
        self.record['windows'] = [pair()]*3
        r = self.audit()['development']
        self.assertIsNone(r['gain_pct_matched_quiet'])
        self.assertEqual(r['counts']['neither_usable'], 3)

    def test_wrong_slots_and_missing_evidence(self):
        self.e['updates'][0]['timing'] = None
        with self.assertRaises(ValueError):
            self.audit()
        self.record['windows'][0] = pair(14, 14, 4, 5)
        self.assertEqual(self.audit()['development']['counts']['gain'], 1)
        for source in self.sources['sources']:
            source['independent_of_target_fit'] = False
        with self.assertRaises(ValueError):
            self.audit()

    def test_denominators_for_every_three_window_pattern(self):
        # Independent counts from the eight possible outcomes in each of three windows.
        cases = dict(neither_usable=pair(), control_only=pair(3, 0, 4), forward_only=pair(0, 6, None, 6),
                     different_reports=pair(3, 6, 4, 6), both_quiet=pair(3, 3, 4, 4),
                     gain=pair(3, 3, 4, 5), loss=pair(3, 3, 5, 4), both_warned=pair(3, 3, 5, 5))
        for pattern in product(cases, repeat=3):
            a, b, c = [classify(cases[key], 15) for key in pattern]
            r = summarize([('flight', 'session', a+b+c)], 0)
            balance = r['warning_balance']
            self.assertEqual(balance['matched_change'], pattern.count('gain')-pattern.count('loss'))
            self.assertEqual(balance['unmatched_change'],
                             pattern.count('different_reports')+pattern.count('forward_only'))
            self.assertEqual(balance['raw_change'], balance['matched_change']+balance['unmatched_change'])
            for name in ('gain', 'loss'):
                for rate in r[name+'_pct_scheduled'].values():
                    self.assertAlmostEqual(rate, 100*pattern.count(name)/3)
            quiet = pattern.count('gain')+pattern.count('both_quiet')
            self.assertEqual(r['gain_pct_matched_quiet'],
                             100*pattern.count('gain')/quiet if quiet else None)

    def test_no_optical_entry_is_undefined(self):
        self.e.update(link='radio_only', entry_us=None)
        self.outcomes['entries'] = []
        result = self.audit()['development']
        self.assertEqual((result['scheduled'], result['radio_only']), (0, 1))
        self.assertIsNone(result['gain_pct_matched_quiet'])
        for name in ('matched', 'gain', 'loss'):
            self.assertTrue(all(v is None for v in result[name+'_pct_scheduled'].values()))

    def test_incomplete_video(self):
        clock = self.s['clock']
        clock['exposures_us'] = clock['exposures_us'][:61]
        clock['check_us'][1] = [5000000, 4999000, 5001000]
        with self.assertRaises(ValueError):
            self.audit()
        self.record['windows'][1:] = [pair(), pair()]
        result = self.audit()['development']
        self.assertEqual(result['scheduled'], 3)
        self.assertEqual(result['by_matched_windows'], [0, 1, 0, 0])
        self.assertEqual(result['counts']['gain'], 1)

    def test_split_conflict(self):
        self.data['segments'].append(dict(deepcopy(self.s), recording='elsewhere', split='evaluation'))
        self.outcomes['entries'].append(dict(deepcopy(self.record), recording='elsewhere'))
        self.assertIsNone(self.audit())

    def test_private_cli(self):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(list(map(str, FILES))), 0)
            self.assertEqual(main(['sensitive-path', 'register', 'outcomes']), 1)
        for private in (self.s['session'], self.s['recording'], self.e['flight'], 'sensitive-path'):
            self.assertNotIn(private, output.getvalue())


if __name__ == '__main__':
    unittest.main()
