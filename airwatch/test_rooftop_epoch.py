"""Synthetic evidence only. No positions, flight records, frame files or network."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .rooftop_coverage import coverage, main as coverage_main
from .rooftop_manifest import audit, main, packets, represented_epoch, timestamp_error
from .rooftop_schedule import Packet, pair
from .test_rooftop_manifest import EXAMPLE


V2 = EXAMPLE.with_name('synthetic_rooftop_v2.json')


class DatingTests(unittest.TestCase):
    def test_independent_timestamp_corners(self):
        for origin, clock, stamp in product((-10**18, 0, 10**18), (0, 2, 1000), (0, 1, 200)):
            evidence = dict(basis='independent_epoch', record='synthetic', epoch_us=origin,
                            clock_error_us=clock, stamp_error_us=stamp)
            actual = represented_epoch(evidence, origin+450000, 99)[1]
            outcomes = [origin+x+y for x, y in product((-clock, clock), (-stamp, stamp))]
            self.assertEqual(actual, (min(outcomes), max(outcomes)))

    def test_age_corners(self):
        n = 0
        for origin, clock, digit, low, width in product(
                (-10**18, 0, 10**18), (0, 7, 2000), (0, 1, 100), (0, 20000, 300000), (0, 1, 99999)):
            receipt = dict(record='test-r', clock_error_us=clock, stamp_error_us=digit)
            evidence = dict(basis='independent_age', record='test-t', age_us=[low, low+width])
            actual = represented_epoch(evidence, origin, timestamp_error(receipt))[1]
            outcomes = [origin+x+y-a for x, y, a in
                        product((-clock, clock), (-digit, digit), (low, low+width))]
            self.assertEqual(actual, (min(outcomes), max(outcomes)))
            n += 1
        self.assertEqual(n, 243)

    def test_half_microsecond_and_tolerance(self):
        def result(low, high, frame, lock=0):
            item = dict(basis='independent_age', record='test', age_us=[low, high])
            state = represented_epoch(item, 400000, 2000)[1]
            return pair([100000], lock, Packet('x', 400000, state), frame, 2000, True)
        self.assertEqual(result(260000, 340000, 8000), 'bounded_pair')
        self.assertEqual(result(260000, 340001, 8000), 'pair_sensitive')
        self.assertEqual(result(300000, 300001, 0, 100000), 'epoch_before_lock')
        self.assertEqual(result(300000, 300000, 0, 100000), 'pair_sensitive')


class FieldEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(V2.read_text(encoding='utf8'))
        self.s = self.data['segments'][0]
        self.c, self.radio = self.s['clock'], self.s['radio']
        self.updates = self.s['encounters'][0]['updates']

    def test_legacy_reproduction(self):
        before = json.loads(EXAMPLE.read_text(encoding='utf8'))
        expected = audit(before)
        original = deepcopy(self.data)
        result = audit(self.data)
        self.assertEqual(result.pop('first_update_evidence'),
                         {'independent_epoch': 6, 'independent_age': 6})
        self.assertEqual(result, expected)
        self.assertEqual(result['counts']['stable_nearest_pairs'], 12)
        self.assertEqual(result['counts']['two_stable_windows'], 3)
        a = packets(before['segments'][0]['encounters'][0]['updates'])
        self.assertEqual(packets(self.updates, evidence=Counter(), error=2000), a)
        self.assertEqual(self.data, original)
        self.assertEqual(coverage(before)['by_split'], coverage(self.data)['by_split'])

    def test_unsupported_epochs_do_not_fall_back(self):
        for basis in ('receipt_only', 'last_contact', 'source_update', 'assumed_age', 'target_fit'):
            fresh = dict(key='test-fresh', receipt_us=2900000, timing=dict(basis=basis))
            self.updates.insert(1, fresh)
            answer = audit(self.data)
            self.assertFalse(answer['complete_for_review'])
            self.assertEqual(answer['first_update_evidence'][basis], 1)
            self.assertEqual(answer['counts']['bounded_pair'], 11)
            self.assertEqual(answer['counts']['unknown_epoch'], 1)
            self.updates.pop(1)
        for p in self.updates[:3]:
            p['timing'] = None
        counts = audit(self.data)['counts']
        self.assertEqual((counts['unknown_epoch'], counts['windows'], counts['nominal_windows'],
                          counts['bounded_windows']), (3, 3, 2, 2))

    def test_independent_age_uncertainty(self):
        for p in self.updates[:3]:
            p['timing'] = dict(basis='independent_age', record='test-age', age_us=[240000, 360000])
        a = audit(self.data)['counts']
        self.assertEqual((a['pair_sensitive'], a['nominal_windows'], a['bounded_windows']), (3, 3, 2))

    def test_bin_and_retransmission(self):
        copy = dict(self.updates[1], receipt_us=4100000, timing=None)
        self.updates.insert(2, copy)
        self.assertEqual(audit(self.data)['counts']['duplicates'], 1)
        self.assertEqual(audit(self.data)['counts']['bounded_pair'], 12)
        self.updates[1]['receipt_us'] = 3999000
        self.assertEqual(audit(self.data)['counts']['receipt_sensitive'], 1)
        copy['timing'] = self.updates[1]['timing']
        with self.assertRaises(ValueError):
            audit(self.data)

    def test_missing_source_and_budget(self):
        self.radio['source'] = 'unverified'
        self.assertEqual(audit(self.data)['counts']['unknown_epoch'], 12)
        self.radio['source'] = 'documented_archive'
        self.updates[0]['timing']['clock_error_us'] = None
        self.updates[1]['timing']['record'] = None
        answer = audit(self.data)
        self.assertEqual(answer['counts']['unknown_epoch'], 2)
        for k in ('missing_epoch_evidence', 'missing_age_evidence'):
            self.assertEqual(answer['first_update_evidence'][k], 1)
        self.radio['receipt']['record'] = None
        answer = audit(self.data)
        self.assertEqual(answer['counts']['unknown_receipt_error'], 12)
        self.assertEqual(answer['first_update_evidence']['missing_receipt_bound'], 5)

    def test_unqualified_clock_withholds_timing(self):
        for code in ('missing_camera_record', 'failed_clock_check', 'camera_time_budget',
                     'noninterior_clock_check'):
            clock = self.s['clock'] = deepcopy(self.c)
            if code == 'missing_camera_record':
                clock['record'] = None
            elif code == 'failed_clock_check':
                clock['check_us'][0] = [2000000, 2010000, 2011000]
            elif code == 'camera_time_budget':
                clock['row_error_us'] = 26000
            else:
                clock['fit_us'][0] = [-1000000, -1000000, -1000000]
                clock['check_us'][0] = [0, -1000, 1000]
            result = audit(self.data)
            self.assertIn(code, result['segments_with_issue'])
            counts = result['counts']
            self.assertEqual((counts['windows'], counts['nominal_windows'], counts['bounded_windows'],
                              counts['no_camera_clock']), (3, 0, 0, 12))

    def test_conflict_and_ambiguous_link(self):
        self.s['encounters'][0]['link'] = 'ambiguous'
        result = coverage(self.data)
        self.assertFalse(result['manifest']['complete_for_review'])
        self.assertEqual(result['by_split']['development']['bounded_by_link']['ambiguous'], [0, 0, 0, 1])
        self.data['segments'].append(dict(self.s, recording='different', split='evaluation'))
        self.assertIsNone(coverage(self.data)['by_split'])

    def test_reject_undocumented_substitutions(self):
        for change in (dict(age_us=[-1, 1000]), dict(age_us=[True, 1000]), dict(record=''),
                       dict(age_us=[500, 300]), dict(basis='last_contact'), dict(record=55)):
            alt = deepcopy(self.data)
            alt['segments'][0]['encounters'][0]['updates'][1]['timing'].update(change)
            with self.assertRaises(ValueError):
                audit(alt)
        self.updates[0]['state_us'] = [1, 2]
        with self.assertRaises(ValueError):
            audit(self.data)

    def test_redaction_and_status(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'synthetic-private.json'
            raw = json.dumps(self.data)
            for content, code in ((raw, 0), (raw.replace('independent_epoch', 'private'), 1),
                                  (raw.replace('local_receiver', 'synthetic-unknown'), 2),
                                  (raw.replace('true', 'NaN'), 1)):
                path.write_text(content, encoding='utf8')
                for cli in (main, coverage_main):
                    output = StringIO()
                    with redirect_stdout(output), redirect_stderr(output):
                        self.assertEqual(cli([str(path)]), code)
                    for mark in ('private', 'synthetic-', 'test-', '2800000'):
                        self.assertNotIn(mark, output.getvalue())
