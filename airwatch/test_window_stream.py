import json
import unittest

import numpy as np

from sitegeo import llh
from . import clock_window as model
from .arrival import ArrivalQueue
from .test_step_replay import setup
from .window_stream import stream


def events():
    frames,feed = setup([55.,0.,0.])
    data = [dict(kind='frame',arrival_s=f['t'],data=f) for f in frames]
    for t,p in zip(feed.stamps['A'],feed.points['A'],strict=True):
        x,y,h = llh(p).tolist()
        row = dict(id='A',t=t,lon=x,lat=y,h=h)
        data.append(dict(kind='report',arrival_s=t+.05,data=row))
    return sorted(data,key=lambda e:e['arrival_s'])


class StreamTests(unittest.TestCase):
    def test_matches_delayed_batch(self):
        frames,feed = setup([55.,0.,0.])
        stamps = np.array(feed.stamps['A'][:-1])
        positions = np.asarray(feed.points['A'][:-1])[None]
        w,result = model.infer(stamps,positions,np.zeros(3),frames)
        q = ArrivalQueue()
        values = list(stream(events(),q,'A'))
        json.dumps(values,allow_nan=False)
        self.assertEqual(len(values),50)
        self.assertEqual(values[-1]['status'],'end_of_recording')
        self.assertIsNone(values[-1]['decision_s'])
        for i,r in enumerate(values[:-1]):
            self.assertGreaterEqual(r['decision_s']+1.e-8,w.release[i]+.25)
            self.assertEqual(r['observed_frames'],w.valid[i].sum())
            for k,v in result.items():
                x = r['methods'][k]
                if np.isnan(v[0,i]):
                    self.assertIsNone(x['lower_m'])
                else:
                    self.assertAlmostEqual(x['lower_m'],max(0.,v[0,i]-18.),places=5)
                    self.assertEqual(x['status']=='conditional_discrepancy',i>=27)
        self.assertTrue(values[-2]['simulated_flush'])
        with self.assertRaises(ValueError):
            list(stream([],q,'A'))

    def test_interruptions(self):
        for mode in ('epoch','eye','invalid','missing','sparse'):
            data = events()
            for e in data:
                d = e['data']
                if e['kind']=='frame':
                    if mode=='epoch' and d['t']>=5.4:
                        d['epoch'] = 'b'
                    if mode=='eye' and d['t']>=5.4:
                        d['observations'][0]['eye_enu'][0] = 1.
                    if mode=='missing' and 4.9<=d['t']<=5.5:
                        d['observations'] = []
                if e['kind']=='report' and d['t']==5.2 and mode=='invalid':
                    d['position_valid'] = False
            if mode=='sparse':
                data = [e for e in data if e['kind']!='frame' or not 5.4<=e['data']['t']<5.6]
            out = list(stream(data,ArrivalQueue(),'A'))
            status = dict(invalid='invalid_position',missing='no_direction',sparse='camera_gap')
            self.assertEqual(out[26]['status'],status.get(mode,'camera_change'))
            self.assertNotEqual(out[27]['methods']['nearest']['status'],'conditional_discrepancy')

    def test_no_frames_or_reports(self):
        for kind,n in [('frame',0),('report',50)]:
            out = list(stream((e for e in events() if e['kind']==kind),ArrivalQueue(),'A'))
            self.assertEqual(len(out),n)
            self.assertTrue(all(r['status']=='no_exposure' for r in out))

    def test_mixed_centers(self):
        data = events()
        frame = data[0]['data']
        frame['observations'].append(dict(eye_enu=[2.,0.,0.],ray_enu=[1.,0.,0.]))
        with self.assertRaises(ValueError):
            list(stream(data,ArrivalQueue(),'A'))
