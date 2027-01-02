"""Rehearse the full optical index, selected report and projected-score audit."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from .rooftop_paired import compare, load, main
from .rooftop_score import check_score, pixel, squared


EXAMPLES = Path(__file__).resolve().parents[1]/'docs/examples'
FILES = tuple(EXAMPLES/('synthetic_'+s+'.json') for s in (
    'rooftop_v2', 'timing_sources', 'rooftop_score'))


class ScoreRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.data, self.sources, self.outcomes = map(load, FILES)
        self.segment = self.data['segments'][0]
        self.row = self.outcomes['entries'][0]
        self.a = self.row['anchors_px']
        self.p = self.row['projections_px']
        self.w = self.row['windows']

    def audit(self):
        return compare(self.data, self.sources, self.outcomes)['paired']['development']

    def test_paired_example(self):
        saved = deepcopy((self.data, self.sources, self.outcomes))
        result = self.audit()
        self.assertEqual(saved, (self.data, self.sources, self.outcomes))
        self.assertEqual(result.pop('score_support'), dict(control_pairs=8, forward_pairs=8,
                         shared_pairs=7, control_scores=3, forward_scores=3))
        older = load(EXAMPLES/'synthetic_rooftop_track.json')
        self.assertEqual(result, compare(self.data, self.sources, older)['paired']['development'])
        self.assertEqual(result['counts']['gain'], 1)
        self.assertEqual(result['counts']['loss'], 1)

    def test_vector_cancellation_and_scale(self):
        def pair(x, y):
            return pixel([x, y]), pixel([0, 0])
        a = pair(3, 4)
        self.assertEqual(squared([a, pair(-3, -4)], 1000), 0)
        self.assertEqual(squared([a, a], 1000), 25)
        self.assertEqual(squared([a, a, a, a], 500), 100)
        self.assertEqual(squared([pair(.3, .4)]*2, 100), 25)
        self.assertTrue(check_score(dict(mask=5, score=5), {0: a, 2: a}, 1000))
        for result in (dict(mask=5, score=5-1e-12), dict(mask=5, score=6), dict(mask=3, score=5)):
            with self.assertRaises(ValueError):
                check_score(result, {0: a, 2: a}, 1000)
        b = pair(4.99999999999, 0)
        with self.assertRaises(ValueError):
            check_score(dict(mask=3, score=5), {0: b, 1: b}, 1000)

    def test_same_mask_wrong_evidence(self):
        for obj, k, v in [(self.p[0], 'key', 'pos2'), (self.p[0], 'control', None),
                          (self.p[1], 'forward', self.p[0]['forward']),
                          (self.p, 3, self.p[2]), (self.p, 0, None),
                          (self.a, 15, self.a[16]), (self.a, 14, [True, 516]),
                          (self.w[0]['control'], 'score', 4.1),
                          (self.w[0]['forward'], 'score', 4.999999999999),
                          (self.segment['geometry'], 'focal_px', 8001),
                          (self.row, 'projections_px', self.p[:-1]), (self.row, 'anchors_px', self.a[:-1])]:
            old, obj[k] = obj[k], v
            with self.assertRaises(ValueError):
                self.audit()
            obj[k] = old
        self.assertEqual(self.audit()['score_support']['shared_pairs'], 7)

    def test_latest_update_with_same_frame(self):
        updates = self.segment['encounters'][0]['updates']
        new = deepcopy(updates[0])
        new.update(key='replacement', receipt_us=updates[0]['receipt_us']+10_000)
        updates.insert(1, new)
        with self.assertRaises(ValueError):
            self.audit()
        self.p[0]['key'] = new['key']
        self.assertEqual(self.audit()['counts']['matched'], 2)

    def test_no_cherry_picking_and_singleton(self):
        v = self.w[1]['forward']
        v.update(mask=1, score=None, frames=[65, None, None, None])
        with self.assertRaises(ValueError):
            self.audit()
        self.p[5]['forward'] = None
        result = self.audit()
        self.assertEqual(result['score_support']['forward_pairs'], 7)
        self.assertEqual(result['score_support']['forward_scores'], 2)
        self.assertEqual(result['counts']['control_only'], 1)
        v['score'] = 0
        with self.assertRaises(ValueError):
            self.audit()

    def test_no_geometry(self):
        self.segment['geometry'] = None
        with self.assertRaises(ValueError):
            self.audit()
        for w in self.w:
            for item in w.values():
                item.update(mask=0, frames=[None]*4, score=None)
        self.row['projections_px'] = [None]*12
        result = self.audit()
        self.assertFalse(any(result['score_support'].values()))
        self.assertEqual(result['counts']['neither_usable'], 3)

    def test_cli_privacy(self):
        text = StringIO()
        with redirect_stdout(text):
            self.assertEqual(main(list(map(str, FILES))), 0)
        self.assertIn('score_support', text.getvalue())
        self.assertNotIn('test-flight', text.getvalue())
        self.assertNotIn('pos1', text.getvalue())
        self.p[0]['key'] = 'SENSITIVE-EXAMPLE'
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)/'scores.json'
            out.write_text(json.dumps(self.outcomes), encoding='utf-8')
            with redirect_stdout(text):
                self.assertEqual(main(list(map(str, (*FILES[:2], out)))), 1)
        self.assertNotIn('SENSITIVE-EXAMPLE', text.getvalue())
