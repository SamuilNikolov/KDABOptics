from copy import deepcopy
import json
import unittest

import numpy as np

from sitegeo import llh,origin
from .arrival import ArrivalQueue
from .rate_capture import capture
from .rate_stream import stream,velocity
from .test_step_replay import setup


def inputs():
    frames,feed = setup([0.,0.,0.])
    events = []
    for frame in frames:
        t = frame['t']
        events.append(dict(kind='frame',arrival_s=t,data=frame))
    for t,p in zip(feed.stamps['A'],feed.points['A'],strict=True):
        lon,lat,h = llh(p).tolist()
        row = dict(id='A',t=t,lon=lon,lat=lat,h=h,velocity_enu_mps=[5. if t>=5. else 0.,35.,0.])
        events.append(dict(kind='report',arrival_s=t+.05,data=row))
    return sorted(events,key=lambda e:e['arrival_s'])


class RateStreamTests(unittest.TestCase):
    def test_stream_and_batch_equivalence(self):
        frames,feed = setup([0.,0.,0.])
        data = capture(frames,feed,5)
        q = ArrivalQueue(.25)
        results = list(stream(inputs(),q,'A'))
        json.dumps(results,allow_nan=False)
        self.assertEqual(len(results),50)
        for i,r in enumerate(results):
            self.assertEqual(r['t'],feed.stamps['A'][i])
            self.assertEqual(r['status'],data[i,1.]['status'])
            if r['status']=='estimated':
                self.assertGreaterEqual(r['decision_s']+1.e-8,r['t']+.75)
                self.assertEqual(r['span']['status'],'no_scale')
                self.assertAlmostEqual(r['reported']['right_mps'],5. if i>=25 else 0.,places=6)
        self.assertEqual(results[25]['reported']['status'],'below_threshold')
        self.assertEqual(results[26]['reported']['status'],'discrepancy')
        self.assertAlmostEqual(results[27]['reported']['score_mps'],5.)
        self.assertIsNone(results[-1]['decision_s'])

    def test_true_track_is_not_heading(self):
        x,y,h = origin
        row = dict(lon=x,lat=y,h=h,heading_deg=90.,ground_speed_mps=20.,vertical_speed_mps=2.)
        self.assertIsNone(velocity(row))
        np.testing.assert_allclose(velocity(dict(row,track_deg=0.)),[0.,20.,2.],atol=1.e-8)
        np.testing.assert_allclose(velocity(dict(row,track_deg=90.)),[20.,0.,2.],atol=1.e-8)
        for extra in (dict(track_deg=360.),dict(velocity_enu_mps=[0.,0.]),
                      dict(velocity_enu_mps=[1.,2.,3.],track_deg=1.)):
            with self.assertRaises(ValueError):
                velocity(dict(row,**extra))

    def test_missing_velocity_and_report_interrupt_votes(self):
        events = inputs()
        for event in events:
            if event['kind']=='report' and event['data']['t']==6.:
                del event['data']['velocity_enu_mps']
        out = list(stream(events,ArrivalQueue(),'A'))
        self.assertEqual(out[30]['reported']['status'],'velocity_missing')
        self.assertEqual(out[32]['reported']['status'],'accumulating')
        self.assertEqual(out[33]['reported']['status'],'discrepancy')
        sparse = [e for e in events if e['kind']!='report' or e['data']['t']!=6.]
        out = list(stream(sparse,ArrivalQueue(),'A'))
        self.assertEqual(len(out),49)
        self.assertEqual(out[30]['reported']['status'],'accumulating')

    def test_conflict_and_epoch(self):
        events = inputs()
        conflict = deepcopy(next(e for e in events if e['kind']=='report' and e['data']['t']==5.))
        conflict['data']['velocity_enu_mps'][0] = 999.
        events.append(conflict)
        events.sort(key=lambda e:e['arrival_s'])
        for e in events:
            if e['kind']=='frame' and e['data']['t']>=7.:
                e['data']['epoch'] = 1
        q = ArrivalQueue()
        out = list(stream(events,q,'A'))
        self.assertEqual(q.counts['report_conflict'],1)
        self.assertEqual(out[24]['status'],'link_interrupted')
        self.assertEqual(out[25]['status'],'invalid_position')
        self.assertEqual(out[34]['status'],'epoch_change')
        self.assertEqual(out[35]['status'],'no_link')

    def test_no_optical_frames(self):
        out = list(stream((e for e in inputs() if e['kind']=='report'),ArrivalQueue(),'A'))
        self.assertEqual(len(out),50)
        self.assertEqual({r['status'] for r in out},{'no_exposure'})
