"""Synthetic audit only. No raw receiver records or field images."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .rooftop_manifest import audit, main
from .rooftop_schedule import Packet, distinct, inventory, pair, select


EXAMPLE = Path(__file__).resolve().parents[1]/'docs/examples/synthetic_rooftop.json'


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(EXAMPLE.read_text(encoding='utf-8'))
        self.s = self.data['segments'][0]
        self.e = self.s['encounters'][0]

    def check_issue(self, issue):
        answer = audit(self.data)
        self.assertFalse(answer['complete_for_review'])
        self.assertIn(issue, answer['segments_with_issue'])
        return answer['counts']

    def test_complete(self):
        result = audit(self.data)
        self.assertTrue(result['complete_for_review'])
        self.assertEqual(result['counts']['bounded_pair'], 12)
        self.assertEqual(result['counts']['bounded_windows'], 3)
        self.assertNotIn('test-', json.dumps(result))

    def test_unqualified_geometry_retains_timing(self):
        g = self.s['geometry']
        g['after'][0]['residual_px'] = [-8, 0]
        self.assertTrue(audit(self.data)['complete_for_review'])
        g['after'][0]['residual_px'] = [-8, -1]
        self.assertEqual(self.check_issue('landmark_budget')['windows'], 3)
        g['after'][0]['residual_px'] = None
        self.check_issue('unseen_landmark')
        g['fit'][0] = g['before'][0]['key']
        self.check_issue('landmark_reuse')
        g['before'].pop()
        self.check_issue('changed_landmarks')
        self.check_issue('landmark_coverage')
        self.s['geometry'] = None
        self.check_issue('missing_geometry')

    def test_holdout_timing(self):
        c = self.s['clock']
        c['check_us'][0] = [2000000, 2049000, 2050000]
        self.check_issue('failed_clock_check')
        c['check_us'][0] = c['fit_us'][0]
        self.check_issue('timing_mark_reuse')
        c['check_us'].pop()
        self.check_issue('incomplete_clock')

    def test_clock_gaps_and_jitter(self):
        c = self.s['clock']
        c['row_error_us'] = 25000
        self.check_issue('camera_time_budget')
        c['fit_us'][0][0] = 1
        self.check_issue('invalid_clock_fit')
        c['basis'] = 'pts'
        self.assertEqual(self.check_issue('camera_clock_basis')['no_camera_clock'], 12)
        self.s['clock'] = None
        self.check_issue('missing_camera_clock')

    def test_receipt_is_not_epoch(self):
        r = self.s['radio']
        r['state_basis'] = 'last_contact'
        r['height'] = 'barometric'
        counts = self.check_issue('report_time_basis')
        self.assertEqual(counts['unknown_epoch'], 12)
        self.assertEqual(counts['nominal_windows'], 0)
        self.check_issue('height_basis')
        r['state_basis'] = 'bounded_epoch'
        r['receipt_error_us'] = None
        self.assertEqual(self.check_issue('receipt_time_budget')['unknown_receipt_error'], 12)

    def test_broad_epoch_no_fallback(self):
        for p in self.e['updates'][:3]:
            p['state_us'][0] -= 70000
            p['state_us'][1] += 70000
        self.e['updates'][3]['state_us'] = None
        counts = self.check_issue('incomplete_or_sensitive_slots')
        self.assertEqual(counts['pair_sensitive'], 3)
        self.assertEqual(counts['unknown_epoch'], 1)
        self.assertEqual(counts['nominal_windows'], 3)
        self.assertEqual(counts['bounded_windows'], 2)

    def test_dropouts_and_radio_only(self):
        self.s['encounters'].append(dict(self.e, flight='missing', aircraft=None,
                                         entry_us=None, link='radio_only'))
        self.e['updates'] = []
        self.e['link'] = 'ambiguous'
        self.s['radio']['coverage_us'] = [[0, 100000], [200000, 15000000]]
        self.s['clock']['exposures_us'] = self.s['clock']['exposures_us'][15:-10]
        self.check_issue('short_video')
        self.check_issue('short_prefix')
        self.check_issue('receiver_gap')
        counts = self.check_issue('unresolved_link')
        self.assertEqual((counts['windows'], counts['no_update'], counts['radio_only']),
                         (3, 12, 1))
        self.s['encounters'].pop(0)
        self.assertFalse(audit(self.data)['complete_for_review'])

    def test_cross_split_leakage(self):
        s2 = deepcopy(self.s)
        s2['recording'] = 'second-camera'
        self.data['segments'].append(s2)
        self.assertEqual(audit(self.data)['groups']['flight'], 1)
        s2['split'] = 'evaluation'
        result = audit(self.data)
        self.assertFalse(result['complete_for_review'])
        self.assertEqual(result['split_conflicts'], ['aircraft', 'flight', 'session'])
        self.assertEqual(result['counts']['windows'], 6)

    def test_reject_inconsistent_or_invalid_input(self):
        for field, value in [('receipt_us', 15100000), ('state_us', [4, 3]),
                             ('key', 'pos2'), ('receipt_us', True)]:
            data = deepcopy(self.data)
            data['segments'][0]['encounters'][0]['updates'][0][field] = value
            with self.assertRaises(ValueError):
                audit(data)
        self.s['geometry']['focal_px'] = float('nan')
        with self.assertRaises(ValueError):
            audit(self.data)

    def test_cli_no_identifiers(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'test-local.json'
            for text, status in [(json.dumps(self.data), 0),
                                 (json.dumps(self.data).replace('true', 'false'), 2),
                                 ('{"test-secret":1,"test-secret":2}', 1)]:
                path.write_text(text, encoding='utf-8')
                out = StringIO()
                with patch('sys.argv', ['audit', str(path)]), redirect_stdout(out):
                    self.assertEqual(main(), status)
                self.assertNotIn('test-', out.getvalue())


class ScheduleTest(unittest.TestCase):
    def test_open_left_closed_right_first_receipt(self):
        rows = [Packet('a', 2000000, None), Packet('a', 2400000, None),
                Packet('b', 2800000, None), Packet('c', 3000000, None),
                Packet('c', 3100000, None)]
        items = distinct(rows)
        self.assertEqual(select(items, 2000000, 3000000, 0), (rows[3], True))
        self.assertEqual(select(items, 3000000, 4000000, 0), (None, False))
        self.assertEqual(select(items, 2000000, 3000000, 1), (rows[3], False))
        result = inventory(0, rows, [], None, 1, True)
        self.assertEqual((result['duplicates'], result['no_update']), (2, 11))

    def test_competing_receipts(self):
        a, b = Packet('a', 90, None), Packet('b', 101, None)
        self.assertFalse(select([a, b], 0, 100, 2)[1])
        self.assertTrue(select([a, b], 0, 100, 0)[1])
        with self.assertRaises(ValueError):
            distinct([b, a])

    def test_boundaries_and_ties(self):
        times = [50000, 150000]
        p = Packet('p', 160000, (100000, 100000))
        self.assertEqual(pair(times, 0, p, 0, 0, True), 'bounded_pair')
        self.assertEqual(pair(times, 0, p, 1, 0, True), 'pair_sensitive')
        # Earlier exposure wins the tie. Only the later exposure could cross receipt.
        self.assertEqual(pair(times, 0, p, 0, 20000, True), 'bounded_pair')
        self.assertEqual(pair(times, 160000, p, 0, 0, True), 'no_exposure')
        self.assertEqual(pair(times, 0, p, 0, 0, False), 'receipt_sensitive')
        self.assertEqual(pair(times, 0, Packet('p', 49999, (50000, 50000)),
                              0, 0, True), 'epoch_after_receipt')
        self.assertEqual(pair([50000], 0, Packet('p', 150000, (100000, 100001)),
                              0, 0, True), 'no_exposure')
