import json
import unittest

import numpy as np

from .arrival import ArrivalQueue
from .elevation_stream import stream as original
from .intermittent_height import History, stream
from .test_rate_stream import inputs


def sample(history, t, **kw):
    fit = dict(status='estimated', t=t, window_s=2., first_s=t-.98, last_s=t+.98,
               available_s=t+1., track='A', eye_enu=[0.,0.,0.],
               ray_enu=[.6,.8,0.], rate_rad_s=[0.,0.])
    fit.update(kw)
    return history.push(t, np.array([600.,800.,10.]), fit, t+1.25)


class IntermittentTests(unittest.TestCase):
    def test_complete_history_keeps_same_estimates(self):
        data = inputs()
        ref = list(original(data, ArrivalQueue(), 'A'))
        self.assertTrue(any(r['status']=='estimated' for r in ref))
        for gaps in (0,1,2):
            rows = list(stream(data, ArrivalQueue(), 'A', gaps))
            json.dumps(rows, allow_nan=False)
            for a,b in zip(ref, rows, strict=True):
                self.assertEqual(a, {k:b[k] for k in a})
                if b['status']=='estimated':
                    self.assertEqual(len(b['stamps_s']), 31)
                    self.assertEqual(b['missing_slots'], 0)
            self.assertEqual(rows[-1]['status'], 'end_of_recording')

    def test_missing_does_not_invent_packets(self):
        data = inputs()
        drop = [e for e in data if e['kind']=='report'][21:23]
        events = [e for e in data if e not in drop]
        for gaps in (0,1,2):
            rows = list(stream(events, ArrivalQueue(), 'A', gaps))
            self.assertEqual(len(rows), 48)
            ready = [r for r in rows if r['status']=='estimated']
            self.assertEqual(bool(ready), gaps==2)
            for row in ready:
                self.assertEqual(row['missing_slots'], 2)
                self.assertEqual(len(row['stamps_s']), 29)
                for e in drop:
                    self.assertNotIn(e['data']['t'], row['stamps_s'])

    def test_density_and_gap_limits(self):
        for lost,ok in [({5,6},True), ({5,6,7},False),
                        (set(range(2,14,2)),True), (set(range(2,16,2)),False)]:
            w = History(2)
            for i in range(31):
                if i not in lost:
                    r = sample(w,i/5+.013*(-1)**i)
            self.assertEqual(r['status']=='ready',ok)

    def test_barriers(self):
        for kw in [dict(track='B'), dict(eye_enu=[0.,0.,.02]),
                   dict(status='invalid_position'), dict(status='broken_track')]:
            w = History(2)
            for i in range(31):
                r = sample(w, i/5, **(kw if i==14 else {}))
            self.assertEqual(r['status'], 'warming_up')
        for t in (0., .1, .5, .8):
            w = History(2)
            sample(w,0.)
            if t==0.:
                with self.assertRaises(ValueError):
                    sample(w,t)
            else:
                self.assertEqual(sample(w,t)['samples'],1)
        for kw in [dict(available_s=1.3), dict(first_s=-.7), dict(last_s=.7)]:
            with self.assertRaises(ValueError):
                sample(History(2),0.,**kw)

    def test_epoch_blocks_reuse(self):
        data = inputs()
        for e in data:
            if e['kind']=='frame' and e['data']['t']>=5.:
                e['data']['epoch'] = 1
        rows = list(stream(data, ArrivalQueue(), 'A', 2))
        self.assertEqual(len(rows), 50)
        self.assertFalse(any(r['status']=='estimated' for r in rows))
