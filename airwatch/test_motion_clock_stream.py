import json
import unittest

import numpy as np

from .arrival import ArrivalQueue
from .clock_stream import stream as original
from .motion_clock_stream import History, stream
from .test_rate_stream import inputs


class MotionStreamTests(unittest.TestCase):
    def test_short_baseline_and_latency(self):
        old = list(original(inputs(), ArrivalQueue(), 'A'))
        new = list(stream(inputs(), ArrivalQueue(), 'A', 6.))
        json.dumps(new, allow_nan=False)
        self.assertEqual(sum('sign' in a for a in new), 11)
        for a, b in zip(old, new, strict=True):
            for k in ('t', 'decision_s', 'simulated_flush', 'epoch'):
                self.assertEqual(a[k], b[k])
            if 'interval_s' in a:
                model = b['models']['constant']
                np.testing.assert_allclose(a['interval_s'], [model['low_s'], model['high_s']])
                self.assertEqual(b['sign'], 0)
                self.assertGreaterEqual(b['decision_s'], b['last_exposure_s'] + .25 - 1.e-7)
            else:
                self.assertNotIn('sign', b)

    def test_rolling_90_seconds_and_link_reset(self):
        q = History(90.)
        def push(i, track='a', east=0.):
            t = i/5
            fit = dict(status='estimated', t=t, eye_enu=[east, 0., 0.], track=track,
                       ray_enu=[0., 1., 0.], rate_rad_s=[0., 0.], first_s=t-1, last_s=t+1)
            return q.push(t, np.array([0., 600., 0.]), fit)
        for i in range(500):
            row = push(i)
            self.assertEqual(row['status'], 'warming_up' if i < 450 else 'ready')
        self.assertEqual(row['samples'], 451)
        self.assertEqual(row['from_s'], 49/5)
        self.assertEqual(q.solve(3., .25)['sign'], 0)
        self.assertEqual(push(500, 'b')['samples'], 1)
        self.assertEqual(push(501, 'b', east=.1)['samples'], 1)
        self.assertEqual(push(503, 'b', east=.1)['samples'], 1)

    def test_missing_invalid_epoch_and_end(self):
        for kind in ('missing', 'invalid', 'epoch'):
            data = inputs()
            for e in data.copy():
                t = e['data']['t']
                if e['kind']=='report' and t==5.:
                    if kind=='missing':
                        data.remove(e)
                    if kind=='invalid':
                        e['data'] = dict(id='A', t=t, position_valid=False)
                if e['kind']=='frame' and kind=='epoch' and t>=5.:
                    e['data']['epoch'] = 3
            result = list(stream(data, ArrivalQueue(), 'A', 6.))
            self.assertFalse(any('models' in a for a in result))
            self.assertIsNone(result[-1]['decision_s'])

    def test_no_early_result_or_future_change(self):
        data = inputs()
        self.assertFalse(any('models' in r for r in stream(data, ArrivalQueue(), 'A')))
        def live(events):
            return [a for a in stream(events, ArrivalQueue(), 'A', 6.)
                    if not a['simulated_flush'] and a['decision_s'] is not None and a['decision_s']<=8.9]
        prefix = live([e for e in data if e['arrival_s']<=8.9])
        self.assertTrue(any('models' in a for a in prefix))
        self.assertEqual(prefix, live(data))
        for kwargs in (dict(duration=5.), dict(duration=91.), dict(bound=0.), dict(sigma=float('nan'))):
            with self.assertRaises(ValueError):
                list(stream([], ArrivalQueue(), 'A', **kwargs))
