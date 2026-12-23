import json
import unittest

from .replay_check import SAMPLES
from .test_source_health import image, packet, tick
from .track_brief import describe, indication, lines, summarize


class BriefTests(unittest.TestCase):
    def test_squall(self):
        with (SAMPLES/'squall.jsonl').open(encoding='utf8') as f:
            r = summarize(lines(f), 'S04')
        json.dumps(r, allow_nan=False)
        first = r['first']
        self.assertEqual(r['links'], dict(history_only=40, unique=36, none=4))
        self.assertEqual(sum(r['active_packets'].values()), 5)
        self.assertEqual(first['estimate'], 'persistent')
        self.assertEqual(first['support'], 'history_only')
        self.assertAlmostEqual(first['decision_s']-r['first_exposure_s'], 5.26, places=2)
        self.assertAlmostEqual(first['right_up_m'][0], 24.97, places=2)
        self.assertAlmostEqual(first['right_up_m'][1], 10.39, places=2)
        self.assertEqual(r['pose_change_windows']['roll_deg'], 60)
        self.assertEqual(r['comparable_scales'], 0)
        self.assertIn('provisional', ' '.join(describe(r)))

    def test_heavy(self):
        with (SAMPLES/'heavy.jsonl').open(encoding='utf8') as f:
            r = summarize(lines(f), 'A')
        self.assertIsNone(r['first'])
        self.assertEqual((r['scale_conflicts'],r['comparable_scales']), (30,68))
        self.assertEqual(r['pose_change_windows']['heading_deg'], 0)
        self.assertEqual(r['height_status']['estimated'], 39)
        self.assertIn('unproven', ' '.join(describe(r)))

    def test_level_and_unavailable_fit(self):
        event = dict(session=1, t=7., decision_s=7.25)
        gate = dict(source='level', estimate='rolling_mean', right_up_m=[4, 5])
        report = dict(track=2, support='unique', t=6.99, gate=gate)
        for status in ('level_unchanged', 'unsupported_exposure'):
            row = indication(event, dict(report, motion_fit=dict(status=status)))
            self.assertEqual(row['estimate'], 'rolling_mean')
            self.assertEqual(row['right_up_m'], [4, 5])
            self.assertIsNone(row['age_sensitivity'])
            self.assertIsNone(row['split_s'])

    def test_pending_no_exposure_and_no_fix(self):
        r = summarize([packet(0.,position_valid=False), packet(.2), packet(.2,h=20),
                       tick(1.), packet(1.1,'B'), packet(1.1)], 'A')
        self.assertEqual(r['pending_target'], 1)
        self.assertEqual(r['target_released'], dict(conflict=1,no_fix=1))
        self.assertEqual(r['gate_status'], dict(no_exposure=2))
        self.assertEqual(r['links'], dict(none=2))
        self.assertIsNone(r['first_exposure_s'])

    def test_empty_and_timeout(self):
        self.assertEqual(summarize([], 'A')['positions'], 0)
        data = [packet(0.),image(0.),tick(.6),packet(.8),image(.8),tick(1.5)]
        r = summarize(data, 'A')
        self.assertEqual(r['sessions'], 2)
        self.assertEqual(r['positions'], 2)
        self.assertIsNone(r['first'])
