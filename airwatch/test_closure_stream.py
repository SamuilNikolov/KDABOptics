import json
import unittest

from .arrival import ArrivalQueue
from .closure_stream import stream
from .test_rate_stream import inputs


class ConsistencyStream(unittest.TestCase):
    def test_frames_do_not_select_or_block_reports(self):
        events = inputs()
        outputs = []
        for source in [events,[e for e in events if e['kind']=='report']]:
            q = ArrivalQueue()
            out = list(stream(source,q,'A'))
            self.assertEqual(len(out),50)
            self.assertTrue(q.closed)
            self.assertTrue(all(r['decision_s']>=r['t']+.25-1.e-8 for r in out))
            self.assertTrue(out[-1]['simulated_flush'])
            self.assertFalse(out[19]['windows'])
            self.assertEqual(len(out[35]['windows']),2)
            self.assertAlmostEqual(out[-1]['windows'][0]['methods']['endpoints']['norm_mps'],5.,places=6)
            self.assertEqual(q.counts['reports_released'],50)
            json.dumps(out,allow_nan=False)
            outputs.append([r['windows'] for r in out])
        self.assertEqual(*outputs)

    def test_rejections(self):
        events = [e for e in inputs() if e['kind']=='report']
        events[19]['data'].pop('velocity_enu_mps')
        events.insert(23,dict(events[22],data=dict(events[22]['data'],h=5.)))
        q = ArrivalQueue()
        out = list(stream(events,q,'A'))
        self.assertEqual(q.counts['report_conflict'],1)
        self.assertEqual(out[19]['status'],'missing_velocity')
        self.assertEqual(out[22]['status'],'invalid_position')
        self.assertFalse(out[42]['windows'])
        self.assertTrue(out[43]['windows'])
        with self.assertRaises(ValueError):
            list(stream([],q,'A'))
