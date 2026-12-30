"""Hand-counted synthetic encounters for the private timing inventory."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .rooftop_coverage import History, coverage, main
from .rooftop_coverage_check import counts
from .rooftop_manifest import audit
from .test_rooftop_manifest import EXAMPLE


def degrade(updates, windows):
    for j in range(windows):
        for p in updates[4*j:4*j+3]:
            p['state_us'][0] -= 70000
            p['state_us'][1] += 70000


def series():
    data = json.loads(EXAMPLE.read_text(encoding='utf-8'))
    first, = data['segments']
    second = deepcopy(first)
    second['recording'] = 'test-second'
    degrade(second['encounters'][0]['updates'], 2)
    third = deepcopy(first)
    third.update(recording='test-third', session='test-away')
    third['clock']['exposures_us'] = third['clock']['exposures_us'][:61]
    third['clock']['check_us'][1] = [5000000, 4999000, 5001000]
    third['encounters'][0].update(flight='test-short', aircraft=None)
    row, = first['encounters']
    first['encounters'].extend([
        dict(row, flight='test-outage', link='unlinked', aircraft=None, updates=[]),
        dict(row, flight='test-radio', link='radio_only', aircraft=None, entry_us=None)])
    data['segments'].extend([second, third])
    return data


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(EXAMPLE.read_text(encoding='utf-8'))
        self.s = self.data['segments'][0]
        self.e = self.s['encounters'][0]

    def test_asymmetric_coverage(self):
        data = series()
        original = deepcopy(data)
        answer = coverage(data)
        self.assertEqual(data, original)
        self.assertEqual(answer['manifest'], audit(data))
        self.assertFalse(answer['manifest']['complete_for_review'])
        self.assertIn('short_video', answer['manifest']['segments_with_issue'])
        result = answer['by_split']['development']
        self.assertEqual((result['sessions'], result['flights'], result['recordings']), (2, 4, 3))
        self.assertEqual((result['radio_only'], result['optical_encounters']), (1, 4))
        self.assertEqual(result['scheduled_windows'], 12)
        self.assertEqual(result['nominal_to_bounded'],
                         [[1, 0, 0, 0], [0, 1, 0, 0], [0]*4, [0, 1, 0, 1]])
        self.assertEqual(result['bounded_by_link']['unlinked'], [1, 0, 0, 0])
        self.assertEqual(result['bounded_by_link']['independent'], [0, 2, 0, 1])
        for rule, n, by_count, flight, session, full in (
                ('nominal', 7, [1, 1, 0, 2], 4/9, 1/2, 2),
                ('bounded', 5, [1, 2, 0, 1], 1/3, 7/18, 1)):
            x = result[rule]
            self.assertEqual(x['windows'], n)
            self.assertEqual(x['by_count'], by_count)
            self.assertEqual((x['equal_flight']['groups'], x['equal_session']['groups']), (3, 2))
            self.assertAlmostEqual(x['pooled']['window_pct'], 100*n/12)
            self.assertAlmostEqual(x['pooled']['complete_pct'], 100*full/4)
            self.assertAlmostEqual(x['equal_flight']['window_pct'], 100*flight)
            self.assertAlmostEqual(x['equal_session']['window_pct'], 100*session)
            self.assertAlmostEqual(x['equal_flight']['complete_pct'], 100*full/6)
            self.assertAlmostEqual(x['equal_session']['complete_pct'], 100*full/6)
        data['segments'].reverse()
        self.assertEqual(answer, coverage(data))

    def test_all_ten_transitions(self):
        for i in range(4):
            for j in range(i+1):
                data = deepcopy(self.data)
                updates = data['segments'][0]['encounters'][0]['updates']
                del updates[4*i:]
                degrade(updates, i-j)
                r = coverage(data)['by_split']['development']
                self.assertEqual(r['nominal_to_bounded'][i][j], 1)
                self.assertEqual(r['nominal']['windows'], i)
                self.assertEqual(r['bounded']['windows'], j)

    def test_radio_only_and_no_encounters(self):
        self.e.update(link='radio_only', entry_us=None)
        for n in (1, 0):
            r = coverage(self.data)['by_split']['development']
            self.assertEqual((r['sessions'], r['radio_only'], r['flights']), (1, n, n))
            self.assertEqual(r['scheduled_windows'], 0)
            for key in ('nominal', 'bounded'):
                self.assertIsNone(r[key]['pooled']['window_pct'])
                self.assertIsNone(r[key]['equal_flight']['complete_pct'])
                self.assertEqual(r[key]['equal_session']['groups'], 0)
            self.s['encounters'].clear()

    def test_ambiguous_link_and_missing_clock(self):
        self.e['link'] = 'ambiguous'
        self.s['geometry'] = None
        r = coverage(self.data)
        self.assertFalse(r['manifest']['complete_for_review'])
        self.assertEqual(r['by_split']['development']['bounded_by_link']['ambiguous'], [0, 0, 0, 1])
        self.s['clock'] = None
        x = coverage(self.data)['by_split']['development']['bounded']
        self.assertEqual(x['equal_flight']['window_pct'], 0)
        self.assertEqual(x['equal_session']['groups'], 1)

    def test_splits_and_conflicts(self):
        for split in ('evaluation', 'calibration'):
            other = deepcopy(self.s)
            other.update(recording=split, session=split, split=split)
            other['encounters'][0].update(flight=split, aircraft=split)
            self.data['segments'].append(other)
        r = coverage(self.data)
        self.assertTrue(r['manifest']['complete_for_review'])
        self.assertEqual(len(r['by_split']), 3)
        self.assertTrue(all(x['scheduled_windows'] == 3 for x in r['by_split'].values()))
        for key in ('session', 'flight', 'aircraft'):
            data = deepcopy(self.data)
            x, y = data['segments'][:2]
            if key != 'session':
                x, y = x['encounters'][0], y['encounters'][0]
            y[key] = x[key]
            result = coverage(data)
            self.assertEqual(result['manifest']['split_conflicts'], [key])
            self.assertIsNone(result['by_split'])

    def test_accounting_errors(self):
        for pair in ((0, 1), (4, 3), (2, -1), (True, 1)):
            with self.assertRaises(ValueError):
                History('x', 'y', 'independent', *pair)
        def incorrect(*args, **kwargs):
            result = audit(*args, **kwargs)
            result['counts']['nominal_windows'] -= 1
            return result
        with patch('airwatch.rooftop_coverage.audit', incorrect), self.assertRaises(ValueError):
            coverage(self.data)

    def test_control_masks(self):
        mask = bytes([0, 1, 8, 2, 3, 4, 5, 6, 8, 7, 9, 15])*24
        code = bytes([0, 0, 0, 0, 2, 0, 1, 2, 0, 2, 2, 1])*24
        self.assertEqual(counts(mask, code), [0, 1, 2, 3]*24)
        for m, c in ((mask[:-1], code), (mask, bytes(288)), (mask, code[:-1]+b'\x03'),
                     (mask[:-1]+b'\xff', code)):
            with self.assertRaises(ValueError):
                counts(m, c)

    def test_cli(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'test-private.json'
            good = json.dumps(self.data)
            for raw, status in [(good, 0), (json.dumps(series()), 2),
                                (good.replace('"flight":', '"flight": "test-key", "flight":'), 1),
                                (good.replace('"test-flight"', 'NaN'), 1),
                                (good.replace('"test-flight"', '""'), 1),
                                ('{"test-secret":true}', 1)]:
                path.write_text(raw, encoding='utf-8-sig')
                out = StringIO()
                with redirect_stdout(out), redirect_stderr(out):
                    self.assertEqual(main([str(path)]), status)
                self.assertNotIn('test-', out.getvalue())
                self.assertNotIn('2800000', out.getvalue())
                if status != 1:
                    self.assertEqual(json.loads(out.getvalue()), coverage(json.loads(raw)))
            out = StringIO()
            with redirect_stdout(out), redirect_stderr(out):
                self.assertEqual(main([str(path)+'test-missing']), 1)
                with self.assertRaises(SystemExit):
                    main([str(path), 'test-other'])
            self.assertNotIn('test-', out.getvalue())
