import json
import unittest

from .portable_observations import reduced
from .replay_check import SAMPLES,heavy,squall


class BundledTests(unittest.TestCase):
    def test_camera_inputs_exclude_scoring_fields(self):
        for filename in ('heavy.jsonl','squall.jsonl'):
            with (SAMPLES/filename).open(encoding='utf8') as f:
                for line in f:
                    event = json.loads(line)
                    self.assertEqual(reduced(event),event)
                    if event['kind']=='frame':
                        event['data']['reference'] = 'unavailable'
                        for obs in event['data']['observations']:
                            obs['target'] = 'unavailable'
                        self.assertNotIn('unavailable',json.dumps(reduced(event)))

    def test_compare_every_published_squall_packet(self):
        self.assertEqual(squall(),dict(first_s=5.26,right_up_jump_m=[25.46,10.64],
                                      steady_transverse_m=26.09,conditional_height_m=9.88))

    def test_velocity_scale_changes_result(self):
        self.assertEqual(heavy(),dict(position_fast=0,conflicts=30,comparable=68,matched_windows=22,
                                     ray_mps=1.03,span_mps=2.49,free_mps=.16))
