"""Rehearse nominal geometry, support and warning checks without private survey data."""
from collections import Counter
from contextlib import redirect_stdout
from copy import deepcopy
from fractions import Fraction
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from .rooftop_paired import compare, load, main
from .rooftop_projection import camera, derive, project_pair


EXAMPLES = Path(__file__).resolve().parents[1]/'docs/examples'
FILES = tuple(EXAMPLES/('synthetic_'+s+'.json') for s in (
    'rooftop_v2', 'timing_sources', 'rooftop_projection'))


class ProjectionRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.data, self.sources, self.outcomes = map(load, FILES)
        self.segment = self.data['segments'][0]
        self.settings = self.outcomes['cameras']['test-camera']
        self.view = camera(self.settings, self.segment['geometry'])
        self.row = self.outcomes['entries'][0]
        self.p = self.row['positions']
        self.w = self.row['windows']

    def audit(self):
        return compare(self.data, self.sources, self.outcomes)['paired']['development']

    def test_from_camera_to_warning(self):
        saved = deepcopy((self.data, self.sources, self.outcomes))
        projected = derive(self.row, self.view, Counter())
        self.assertEqual(projected[0], dict(key='pos1', control=(1480, 500), forward=(1520, 500)))
        self.assertIsNone(projected[3])
        self.assertEqual(projected[10], dict(key='pos11', control=(1880, 500), forward=None))
        result = self.audit()
        self.assertEqual(saved, (self.data, self.sources, self.outcomes))
        self.assertEqual(result['counts']['gain'], 1)
        self.assertEqual(result['counts']['loss'], 1)
        self.assertEqual(result['counts']['different_reports'], 1)
        self.assertEqual(result['warning_balance']['matched_change'], 0)
        self.assertEqual(result['warning_balance']['raw_change'], 1)
        self.assertEqual(result['score_support'], dict(control_pairs=9, forward_pairs=7,
                         shared_pairs=7, control_scores=3, forward_scores=3))
        self.assertEqual(result['projection_support'], dict(control_outside=0, forward_outside=2,
                         missing_course=0, missing_position=0))

    def test_radial_and_oblique_course(self):
        point = dict(key='example', enu_m=[10, 1020, 30], course_en=[0, 1])
        pair = project_pair(point, self.view, Counter())
        self.assertEqual(pair['control'], (960, 540))
        self.assertEqual(pair['forward'], pair['control'])
        point.update(enu_m=[50, 1020, 50], course_en=[.6, .8])
        pair = project_pair(point, self.view, Counter())
        self.assertEqual(pair['control'], (1280, 380))
        self.assertEqual(pair['forward'], (960+Fraction(440000, 1020), 540-Fraction(160000, 1020)))
        point.update(enu_m=[10, 10, 30], course_en=[0, 1])
        pair = project_pair(point, self.view, Counter())
        self.assertIsNone(pair['control'])
        self.assertEqual(pair['forward'], (960, 540))

    def test_edge_convention(self):
        project = self.view.project
        self.assertIsNone(project((10, 20, 30)))
        self.assertIsNone(project((10, 0, 30)))
        self.assertEqual(project((-950.5, 8020, 570.5)), (-.5, -.5))
        self.assertIsNone(project((-950.501, 8020, 30)))
        self.assertIsNone(project((969.5, 8020, 30)))
        self.assertIsNone(project((10, 8020, -509.5)))
        self.assertIsNone(project((10, 8020, 570.501)))
        self.assertEqual(project((969, 8020, -509)), (1919, 1079))

    def test_no_course_or_coordinates(self):
        self.p[0]['course_en'] = None
        with self.assertRaises(ValueError):
            self.audit()
        self.w[0]['forward'].update(mask=6, frames=[None, 35, 45, None])
        result = self.audit()
        self.assertEqual(result['projection_support']['missing_course'], 1)
        self.assertEqual(result['counts']['gain'], 0)
        self.assertEqual(result['counts']['different_reports'], 2)
        self.p[0]['enu_m'] = None
        self.w[0]['control'].update(mask=6, frames=[None, 35, 45, None])
        result = self.audit()
        self.assertEqual(result['projection_support']['missing_position'], 1)
        self.assertEqual(result['projection_support']['missing_course'], 0)
        self.assertEqual(result['counts']['gain'], 1)
        self.assertEqual(result['track_support']['eligible_pairs'], 9)

    def test_no_geometry(self):
        self.segment['geometry'] = None
        self.outcomes['cameras']['test-camera'] = None
        self.row['positions'] = [None]*12
        for win in self.w:
            for item in win.values():
                item.update(mask=0, frames=[None]*4, score=None)
        result = self.audit()
        self.assertEqual(result['counts']['neither_usable'], 3)
        self.assertFalse(any(result['projection_support'].values()))
        self.assertFalse(any(result['score_support'].values()))

    def test_reject_inconsistent_inputs(self):
        r = self.settings['axes_enu']
        for obj, k, v in [(r, 0, [-1, 0, 0]), (r, 2, [0, 0, 1]), (r, 0, [.999, 0, 0]),
                          (self.settings, 'width', True), (self.settings, 'height', 0),
                          (self.settings, 'center_enu_m', [0, 0, float('inf')]),
                          (self.settings, 'principal_px', [961, 540]),
                          (self.p[0], 'key', 'pos2'), (self.p[0], 'enu_m', None),
                          (self.p[0], 'course_en', [0, 0]), (self.p[0], 'course_en', [1, 1]),
                          (self.p[0], 'course_en', [-1, 0]), (self.p[0], 'enu_m', [335, 5021, 55]),
                          (self.row['anchors_px'], 0, [0, 1080]), (self.p, 1, None),
                          (self.p, 3, self.p[0]), (self.row, 'positions', self.p[1:]),
                          (self.outcomes, 'cameras', {}), (self.outcomes, 'cameras', {'extra': None})]:
            with self.subTest(field=k, value=v):
                old, obj[k] = obj[k], v
                with self.assertRaises(ValueError):
                    self.audit()
                obj[k] = old
        self.row['projections_px'] = [None]*12
        with self.assertRaises(ValueError):
            self.audit()

    def test_one_camera_per_recording(self):
        other = deepcopy(self.segment['encounters'][0])
        other.update(flight='another', aircraft='a2')
        self.segment['encounters'].append(other)
        self.outcomes['entries'].append(dict(deepcopy(self.row), flight='another'))
        self.assertEqual(self.audit()['projection_support']['forward_outside'], 4)
        self.outcomes['entries'][1]['camera'] = self.settings
        with self.assertRaises(ValueError):
            self.audit()

    def test_cli_privacy(self):
        text = StringIO()
        with redirect_stdout(text):
            self.assertEqual(main(list(map(str, FILES))), 0)
        self.assertIn('projection_support', text.getvalue())
        self.assertIn('transverse', text.getvalue())
        self.assertNotIn('24.9389', text.getvalue())
        self.assertNotIn('9.9581', text.getvalue())
        self.assertNotIn('test-flight', text.getvalue())
        self.assertNotIn('test-camera', text.getvalue())
        self.assertNotIn('5020', text.getvalue())
        self.p[0]['enu_m'] = 'SENSITIVE-EXAMPLE'
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)/'projection.json'
            out.write_text(json.dumps(self.outcomes), encoding='utf-8')
            with redirect_stdout(text):
                self.assertEqual(main(list(map(str, (*FILES[:2], out)))), 1)
        self.assertNotIn('SENSITIVE-EXAMPLE', text.getvalue())
