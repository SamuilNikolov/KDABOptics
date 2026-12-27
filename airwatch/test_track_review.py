import json
import unittest

from .position_stream import tape
from .track_review import Review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.data = list(tape('diamond','cancellation'))

    def test_observation_prefix(self):
        r = Review('DEMO')
        rows = list(r.run(self.data))
        self.assertEqual([x['kind'] for x in rows],['initial','revision','summary'])
        self.assertAlmostEqual(r.first['adjusted_m'],25.69,places=2)
        self.assertAlmostEqual(r.final['adjusted_m'],25.84,places=2)
        self.assertEqual(r.final['signed_lower_m'],0.)
        self.assertLessEqual(r.final['decision_s'],r.final['horizon_s'])
        self.assertGreaterEqual(r.final['published_s'],r.final['horizon_s'])
        early = Review('DEMO')
        prefix = [v for v in self.data if v['arrival_s']<=r.first['emitted_s']]
        partial = list(early.run(prefix))
        self.assertEqual(partial[0],rows[0])
        self.assertIsNone(early.final)
        json.dumps(rows,allow_nan=False)

    def test_reported_clock_and_no_cause(self):
        r = Review('DEMO','reported')
        list(r.run(self.data))
        self.assertIsNone(r.first)
        r = Review('DEMO','reported')
        list(r.run(tape('diamond','hidden')))
        self.assertAlmostEqual(r.first['adjusted_m'],-18.51,places=2)
        self.assertIsNone(r.first['signed_lower_m'])
        r = Review('DEMO')
        list(r.run(tape('diamond','hidden')))
        self.assertEqual(r.status()['state'],'no_accepted_change')

    def test_missing_data_and_stale_status(self):
        r = Review('DEMO')
        list(r.run([e for e in self.data if e['kind']!='frame']))
        self.assertEqual(r.status()['state'],'no_camera_link')
        self.assertIsNone(r.first)
        r = Review('OTHER')
        list(r.run(self.data))
        self.assertEqual(r.status()['state'],'no_released_reports')
        self.assertEqual(r.status()['health'],'no_valid_fix')
        r = Review('DEMO')
        list(r.run(self.data))
        list(r.push(dict(kind='tick',arrival_s=r.now+5.)))
        self.assertEqual(r.status()['health'],'stale')
        with self.assertRaises(ValueError):
            list(r.push(self.data[-1]))

    def test_malformed_or_unmatched_input(self):
        with self.assertRaises(ValueError):
            list(Review('DEMO').push(dict(kind='report',arrival_s=1.,data=dict(id='DEMO'))))
        with self.assertRaises(ValueError):
            Review('DEMO','invalid')
        r = Review('DEMO')
        list(r.run([e for e in self.data if e['kind']!='position_receipt']))
        self.assertEqual(r.status()['state'],'no_released_reports')

    def test_repeated_key_with_a_different_claimed_time(self):
        r = Review('DEMO')
        stream = list(self.data)
        first = next(v for v in stream if v['kind']=='report')
        token = first['data']['position_token']
        receipt = next(v for v in stream if v['kind']=='position_receipt' and
                       v['data']['position_token']==token)
        repeat = dict(first,arrival_s=first['arrival_s']+1.,
                      data=dict(first['data'],t=first['data']['t']+1.))
        list(r.run([receipt,first,repeat]))
        self.assertEqual(r.stats['reused'],1)
        self.assertEqual(r.stats['direct'],1)
        self.assertIsNone(r._with_limit({})['signed_lower_m'])
