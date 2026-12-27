import unittest

import numpy as np

from .anchor_stream import Current,CurrentReview,demo
from .test_rebound import track
from .track_review import Review


class CurrentTests(unittest.TestCase):
    def test_stream_prefix_and_link_break(self):
        engine = Current()
        rows = track(60.,0.)
        first = [engine.push(row) for row in rows[:8]]
        self.assertTrue(first[-1]['history_fit'])
        self.assertFalse(first[0]['history_fit'])
        self.assertIsNone(engine.push(np.zeros(rows.shape[1])))
        self.assertEqual(first,[engine.push(row) for row in rows[:8]])
        rows[8,1] = 1.
        self.assertEqual(engine.push(rows[8])['linked_fixes'],1)
        rows[9,2] = rows[8,2]
        with self.assertRaises(ValueError):
            engine.push(rows[9])

    def test_no_camera_no_bounds(self):
        events = [e for e in demo('diamond',60.) if e['kind']!='frame']
        result = list(CurrentReview('DEMO').run(events))
        self.assertEqual(result[-1]['payload_evaluated'],0)
        self.assertEqual(result[-1]['payload_claims'],0)
        for r in result:
            if r['kind']=='payload_limit':
                self.assertIsNone(r['signed_lower_m'])
                self.assertEqual(r['state'],'insufficient_geometry')

    def test_demo_is_causal_and_preserves_review(self):
        events = list(demo('diamond',60.))
        result = list(CurrentReview('DEMO').run(events))
        prior = list(Review('DEMO').run(events))
        self.assertEqual([r for r in result if r['kind'] in ('initial','revision')],prior[:-1])
        payloads = [r for r in result if r['kind']=='payload_limit']
        self.assertEqual(len(payloads),result[-1]['counts']['released'])
        self.assertEqual(result[-1]['payload_claims'],4)
        for r in payloads:
            self.assertLessEqual(r['decision_s'],r['emitted_s'])
            if r['state']=='ahead':
                self.assertGreater(r['signed_lower_m'],10.)
        end = payloads[9]['emitted_s']
        truncated = CurrentReview('DEMO').run(e for e in events if e['arrival_s']<=end)
        self.assertEqual([r for r in truncated if r['kind']=='payload_limit'],
                         [r for r in payloads if r['emitted_s']<=end])

    def test_thresholds_and_missed_changes(self):
        self.assertEqual(list(CurrentReview('DEMO').run(demo('diamond',0.)))[-1]['payload_claims'],0)
        self.assertEqual(list(CurrentReview('DEMO').run(demo('airbus',60.)))[-1]['payload_claims'],0)
        with self.assertRaises(ValueError):
            CurrentReview('DEMO',threshold=11.)
        with self.assertRaises(ValueError):
            CurrentReview('DEMO',method='other')

    def test_no_history_fit_is_not_a_zero_limit(self):
        result = list(CurrentReview('DEMO',method='step').run(demo('diamond',60.)))
        rows = [r for r in result if r['kind']=='payload_limit']
        self.assertTrue(all(r['signed_lower_m'] is None for r in rows[:4]))
        self.assertTrue(any(r['signed_lower_m'] is not None for r in rows[4:]))
