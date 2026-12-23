import json
import unittest

from .arrival import ArrivalQueue
from .memory_stream import METHODS, stream
from .test_rate_stream import inputs
from .track_stream import stream as baseline


def reports(feed):
    return [v for frame in feed for v in frame['reports']]


class StreamTests(unittest.TestCase):
    def test_uninterrupted_baseline(self):
        data = inputs()
        got = reports(stream(data,ArrivalQueue(),'A'))
        reference = reports(baseline(data,ArrivalQueue(),'A'))
        json.dumps(got,allow_nan=False)
        for r,a in zip(got,reference,strict=True):
            self.assertEqual(r['support'],a['support'])
            self.assertEqual(r.get('mean_links'),a.get('mean_links'))
            for k in ('nominal','fast','peak'):
                self.assertEqual({f:v for f,v in r['regions'][k].items() if f!='memory_ratio'},
                                 a['regions'][k])
            self.assertNotIn('calibration_links',r)
        self.assertEqual(got[-1]['since_unique_s'],0.)

    def test_history_age_resets_after_loss(self):
        data = inputs()
        for e in data:
            if e['kind']=='report':
                item = e['data']
                if 3.<=item['t']<6.:
                    item['h'] += 40.
                if item['t']==6.:
                    item['position_valid'] = False
        rows = reports(stream(data,ArrivalQueue(),'A'))
        self.assertEqual(rows[25]['support'],'history_only')
        self.assertAlmostEqual(rows[25]['since_unique_s'],2.2)
        self.assertIsNone(rows[30]['since_unique_s'])
        self.assertEqual(rows[30]['regions']['direct']['status'],'invalid_position')
        self.assertEqual(rows[-1]['since_unique_s'],0.)

    def test_no_camera(self):
        events = [e for e in inputs() if e['kind']=='report']
        rows = reports(stream(events,ArrivalQueue(),'A'))
        self.assertEqual(len(rows),50)
        self.assertTrue(all(a['regions'][k]['status']=='no_exposure' for a in rows for k in METHODS))
