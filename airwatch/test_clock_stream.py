import json
import unittest

from .arrival import ArrivalQueue
from .clock_stream import Window,stream
from .test_rate_stream import inputs


class ClockStreamTests(unittest.TestCase):
    def test_flat_geometry_withholds_vector_and_clock(self):
        rows = list(stream(inputs(),ArrivalQueue(),'A'))
        self.assertEqual(len(rows),50)
        json.dumps(rows,allow_nan=False)
        self.assertEqual([r['t'] for r in rows if 'interval_s' in r],[i/5 for i in range(34,45)])
        for r in rows:
            if 'interval_s' in r:
                self.assertEqual(r['status'],'partial')
                self.assertFalse(r['position_response'])
                self.assertFalse(r['excludes_zero'])
                self.assertEqual(r['interval_s'],[-.25,.25])
                self.assertNotIn('enu_m',r)
                self.assertGreaterEqual(r['decision_s']+1.e-7,r['t']+1.25)
                self.assertAlmostEqual(r['duration_s'],6.)
                self.assertEqual(r['samples'],31)
        self.assertEqual(rows[-1]['status'],'end_of_recording')
        self.assertIsNone(rows[-1]['decision_s'])

    def test_report_change_after_link(self):
        data = inputs()
        for e in data:
            if e['kind']=='report' and e['data']['t']>=2.:
                e['data']['h'] += 25.
        rows = list(stream(data,ArrivalQueue(),'A'))
        self.assertTrue(any(r['status']=='inconsistent' for r in rows))
        for r in rows:
            if r['status']=='inconsistent':
                self.assertNotIn('position_response',r)
        self.assertTrue(all(r['position_response'] for r in rows[40:45]))

    def test_reset_on_loss_or_invalid_fix(self):
        for kind in ('drop','invalid','epoch','camera'):
            data = inputs()
            for e in data.copy():
                t = e['data']['t']
                if e['kind']=='report' and t==5.:
                    if kind=='drop':
                        data.remove(e)
                    if kind=='invalid':
                        e['data'] = dict(id='A',t=t,position_valid=False)
                if e['kind']=='frame':
                    if kind=='epoch' and t>=5.:
                        e['data']['epoch'] = 1
                    if kind=='camera' and 4.5<=t<=5.5:
                        e['data']['observations'] = []
            rows = list(stream(data,ArrivalQueue(),'A'))
            with self.subTest(kind=kind):
                self.assertFalse(any('interval_s' in r for r in rows))
                self.assertEqual(len(rows),49 if kind=='drop' else 50)

    def test_no_future_dependency(self):
        full = list(stream(inputs(),ArrivalQueue(),'A'))
        limit = 8.9
        prefix = [e for e in inputs() if e['arrival_s']<=limit]
        got = list(stream(prefix,ArrivalQueue(),'A'))
        def live(rows):
            return [r for r in rows if r['decision_s'] is not None and
                    r['decision_s']<=limit and not r['simulated_flush']]
        self.assertTrue(any('interval_s' in r for r in live(got)))
        self.assertEqual(live(got),live(full))

    def test_small_timing_jitter_keeps_complete_windows(self):
        events = inputs()
        for event in events:
            if event['kind']=='report':
                event['data']['t'] += event['data']['t']*.001
        rows = list(stream(events,ArrivalQueue(),'A'))
        self.assertEqual(rows[40]['status'],'partial')
        self.assertEqual(rows[40]['samples'],31)
        self.assertAlmostEqual(rows[40]['duration_s'],6.006)

    def test_configuration_and_missing_exposures(self):
        for cfg in ((5,2.),(1,6.),(10,30.),(0,5.)):
            with self.assertRaises(ValueError):
                Window(*cfg)
        with self.assertRaises(ValueError):
            list(stream([],ArrivalQueue(),'A',sigma=0))
        data = (e for e in inputs() if e['kind']=='report')
        rows = list(stream(data,ArrivalQueue(),'A'))
        self.assertEqual({r['status'] for r in rows},{'no_exposure'})
