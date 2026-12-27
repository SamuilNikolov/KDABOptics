import unittest

import numpy as np

from . import tag_adapt as m
from .tag_stream import measured,Prefix,Replay,demo
from .tag_stream_check import benchmark
from .test_rebound import track
from .test_tag_adapt import sample


def report():
    return next(e for e in demo(40.) if e['kind']=='report')


class StreamTests(unittest.TestCase):
    def test_timed_delivery(self):
        stats = benchmark(1)
        self.assertEqual(stats['releases'],64)
        self.assertGreater(stats['claims'],0)
        self.assertGreaterEqual(stats['p99_ms'],stats['p50_ms'])
        with self.assertRaises(ValueError):
            benchmark(0)

    def test_end_to_end_sign_timing_and_absence(self):
        for shift in (55.,-55.,0.):
            stream = Replay('DEMO')
            rows = list(stream.run(demo(shift)))
            self.assertEqual(len(rows),16)
            claims = [r for r in rows if r['estimate_m'] is not None]
            if shift:
                self.assertTrue(claims)
                self.assertGreaterEqual(claims[0]['comparison_s'],8.2)
                self.assertLess(abs(claims[0]['estimate_m']-shift),5.)
                for r in claims:
                    self.assertLessEqual(r['exposure_s'],r['decision_s'])
                    self.assertLessEqual(abs(r['signed_lower_m']),abs(r['estimate_m']))
                    self.assertEqual(r['state'],'ahead' if shift>0. else 'behind')
            else:
                self.assertFalse(claims)
        blank = [x for x in demo(55.) if x['kind']!='frame']
        self.assertTrue(all(r['estimate_m'] is None for r in Replay('DEMO').run(blank)))

    def test_isolated_measurement_clock(self):
        e = report()
        row,now = e['data'],e['arrival_s']
        raw = measured(row,now)
        self.assertEqual(raw.point,measured(row,now+.5).point)
        earlier = measured(dict(row,position_sample_s=row['position_sample_s']-.25),now)
        self.assertAlmostEqual(earlier.point[0]-raw.point[0],.25*55.)
        self.assertIsNone(measured(dict(row,position_sample_s=-5.),now).point)
        self.assertIsNone(measured(dict(row,velocity_t=-1.),now).point)
        for key in ('position_token','position_sample_s','position_t'):
            with self.assertRaises(ValueError):
                measured({k:v for k,v in row.items() if k!=key},now)

    def test_duplicate_and_conflicting_tokens(self):
        e = report()
        r = Replay('DEMO')
        list(r.run([e,e]))
        self.assertEqual(r.counts['repeated_token'],1)
        with self.assertRaises(ValueError):
            list(r.run([dict(e,data=dict(e['data'],h=1000.))]))
        with self.assertRaises(ValueError):
            list(r.run([dict(e,arrival_s=0.)]))

    def test_online_parity_all_rules_and_resets(self):
        rows = track(60.,0.)
        q = sample(rows)
        for mode in m.MODES:
            for method in m.METHODS:
                live = Prefix(method,mode)
                expected = m.apply(q,live.model,mode)[method]
                for i,x in enumerate(rows):
                    value = live.push(x)
                    if not q['active'][i]:
                        self.assertIsNone(value)
                    else:
                        self.assertAlmostEqual(value['signed_lower_m'],expected[i])
                self.assertIsNone(live.push(np.zeros(14)))
                self.assertIsNone(live.push(rows[-1]))
                self.assertEqual(len(live.history),1)
                with self.assertRaises(ValueError):
                    live.push(rows[-1])

    def test_delivery_boundaries(self):
        events = demo(40.)
        r = Replay('DEMO')
        chunks = [value for e in events for value in r.run([e])]
        self.assertEqual(chunks,list(Replay('DEMO').run(events)))
        with self.assertRaises(ValueError):
            demo(130.)
        with self.assertRaises(ValueError):
            Prefix('unknown')
