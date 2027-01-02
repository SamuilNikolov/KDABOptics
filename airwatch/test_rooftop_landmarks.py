"""Verify withheld landmark checks in the complete nominal projection rehearsal."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from .rooftop_paired import compare, load, main


EXAMPLES = Path(__file__).resolve().parents[1]/'docs/examples'
FILES = tuple(EXAMPLES/('synthetic_'+s+'.json') for s in (
    'rooftop_v2', 'timing_sources', 'rooftop_projection', 'rooftop_landmarks'))


class LandmarkRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.data, self.sources, self.outcomes, self.survey = map(load, FILES)
        self.segment = self.data['segments'][0]
        self.g = self.segment['geometry']
        self.record = self.survey['recordings']['test-camera']
        self.first = self.record['held']['hold1']
        self.second = self.record['held']['hold2']
        self.row = self.outcomes['entries'][0]

    def audit(self):
        return compare(self.data, self.sources, self.outcomes, landmarks=self.survey)['paired']['development']

    def withhold(self):
        self.row['positions'] = [None]*12
        for win in self.row['windows']:
            for arm in win.values():
                arm.update(mask=0, frames=[None]*4, score=None)

    def test_surveyed_projection_matches_manifest(self):
        saved = deepcopy((self.data, self.sources, self.outcomes, self.survey))
        checked = self.audit()
        self.assertEqual(checked.pop('landmark_check'), dict(checked=4, held_points=2,
                         missing_geometry=0, outside=0, over_budget=0, recordings=1, unmeasured=0))
        original = compare(self.data, self.sources, self.outcomes)['paired']['development']
        self.assertIsNone(original.pop('landmark_check'))
        self.assertEqual(checked, original)
        self.assertEqual(saved, (self.data, self.sources, self.outcomes, self.survey))
        self.segment['encounters'].append(dict(deepcopy(self.segment['encounters'][0]), flight='other'))
        self.outcomes['entries'].append(dict(deepcopy(self.row), flight='other'))
        self.assertEqual(self.audit()['landmark_check']['checked'], 4)
        self.assertEqual(self.audit()['scheduled'], 6)

    def test_signed_residuals_and_fixed_view(self):
        for obj, key, bad in [
                (self.first, 'before_px', [961, 539]), (self.first, 'after_px', [959, 541]),
                (self.second, 'enu_m', [119, 1020, 40]), (self.second, 'before_px', [1920, 458]),
                (self.first, 'before_px', None), (self.g['after'][0], 'residual_px', None),
                (self.outcomes['cameras']['test-camera'], 'center_enu_m', [11, 20, 30]),
                (self.record['fit_enu_m'], 'fit2', self.first['enu_m']),
                (self.record, 'held', {'hold1': self.first}), (self.survey, 'recordings', {}),
                (self.g['after'][0], 'key', 'relabelled'), (self.g['after'][0], 'zone', 'edge')]:
            with self.subTest(field=key, bad=bad):
                old, obj[key] = obj[key], bad
                with self.assertRaises(ValueError):
                    self.audit()
                obj[key] = old
        with self.assertRaises(ValueError):
            compare(self.data, self.sources, load(EXAMPLES/'synthetic_rooftop_score.json'),
                    landmarks=self.survey)

    def test_budget_equality_and_rounding(self):
        self.first['after_px'] = [952, 540]
        self.g['after'][0]['residual_px'] = [8, 0]
        self.assertEqual(self.audit()['counts']['matched'], 2)
        self.first['after_px'] = [951.999999999, 540]
        with self.assertRaises(ValueError):
            self.audit()
        self.g['after'][0]['residual_px'] = [8.000000001, 0]
        with self.assertRaises(ValueError):
            self.audit()
        self.withhold()
        result = self.audit()
        self.assertEqual(result['counts']['neither_usable'], 3)
        self.assertEqual(result['landmark_check']['over_budget'], 1)

    def test_missing_and_outside_checks(self):
        self.withhold()
        self.first['before_px'] = None
        self.g['before'][0]['residual_px'] = None
        self.second['enu_m'] = [10, 0, 30]
        for phase in ('before', 'after'):
            self.g[phase][1]['residual_px'] = None
        result = self.audit()
        self.assertEqual(result['landmark_check'], dict(checked=1, held_points=2, missing_geometry=0,
                         outside=2, over_budget=0, recordings=1, unmeasured=1))
        self.assertEqual(result['track_support']['eligible_pairs'], 0)
        self.assertEqual(result['scheduled'], 3)
        self.segment['geometry'] = self.survey['recordings']['test-camera'] = None
        self.outcomes['cameras']['test-camera'] = None
        self.assertEqual(self.audit()['landmark_check']['missing_geometry'], 1)

    def test_cli_no_identifiers_and_no_null_bypass(self):
        text = StringIO()
        args = list(map(str, FILES[:3]))+['--landmarks']
        with redirect_stdout(text):
            self.assertEqual(main(args+[str(FILES[-1])]), 0)
        self.assertIn('landmark_check', text.getvalue())
        self.assertNotIn('hold1', text.getvalue())
        self.assertNotIn('test-camera', text.getvalue())
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'SENSITIVE-EXAMPLE.json'
            for data in ('null', '{"recordings":{"SENSITIVE-EXAMPLE":{}},"version":1}'):
                path.write_text(data, encoding='utf-8')
                with redirect_stdout(text):
                    self.assertEqual(main(args+[str(path)]), 1)
        self.assertNotIn('SENSITIVE-EXAMPLE', text.getvalue())
