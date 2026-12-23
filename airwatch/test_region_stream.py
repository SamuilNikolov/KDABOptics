import json
import unittest

import numpy as np

from .arrival import ArrivalQueue
from .delivery_replay import arrivals
from .gap_evidence import Packet
from .region_stream import METHODS,RollingRegion,stream
from .step_stream import stream as reference
from .test_rate_stream import inputs
from .test_step_replay import setup


class RegionStreamTests(unittest.TestCase):
    def test_preserves_step_diagnostics(self):
        data = inputs()
        expected = list(reference(data,ArrivalQueue(),'A'))
        got = list(stream(data,ArrivalQueue(),'A'))
        json.dumps(got,allow_nan=False)
        for f in got:
            del f['camera_epoch']
            for p in f['reports']:
                r = p.pop('region')
                if r['status']=='measured':
                    self.assertEqual(r['persistent'],p['bearing']['time_guarded'])
                    self.assertEqual(r['lower_m'],0.)
                    self.assertEqual(r['last_s'],p['t'])
                    self.assertEqual(r['exposure_s'],f['t'])
                    self.assertGreaterEqual(f['decision_s']+1.e-7,r['exposure_s']+.25)
        self.assertEqual(got,expected)

    def test_lateral_and_radial(self):
        from sitegeo import llh
        for shift,expected in [([25.,0.,-10.],True),([0.,150.,0.],False)]:
            frames,feed = setup(shift)
            reports = []
            for t,p in zip(feed.stamps['A'],feed.points['A'],strict=True):
                x,y,h = llh(p).tolist()
                reports.append(dict(id='A',t=t,lon=x,lat=y,h=h))
            out = stream(arrivals(frames,reports,'prompt',0),ArrivalQueue(),'A')
            final = [r for f in out for r in f['reports']][-1]['region']
            self.assertEqual(final['persistent'],expected)
            np.testing.assert_allclose(final['center_m'],[shift[0],shift[2]],atol=1.e-6)
            self.assertLessEqual(final['lower_m'],np.hypot(shift[0],shift[2]))
            self.assertGreaterEqual(final['upper_m'],np.hypot(shift[0],shift[2]))

    def test_calibration_and_epoch_reset(self):
        obs = dict(track=1,ray_enu=[0.,1.,0.],eye_enu=[0.,0.,0.])
        def packet(i):
            return Packet(i/5,i/5,np.array([25.,1200.,0.]),i,obs,int(i>=80))
        for method in METHODS:
            engine = RollingRegion(method=method)
            out = [engine.push(packet(i)) for i in range(90)]
            self.assertTrue(out[79]['persistent'])
            self.assertEqual(out[80]['status'],'warming_up')
            if method!='nominal':
                self.assertEqual(out[89]['status'],'calibrating')
                self.assertNotIn('persistent',out[89])
            self.assertEqual(engine.push(Packet(18.,18.,None))['status'],'invalid_position')
            self.assertEqual(engine.push(packet(91))['status'],'warming_up')

    def test_unfinished_and_invalid(self):
        events = (e for e in inputs() if e['kind']=='report')
        f, = list(stream(events,ArrivalQueue(),'A'))
        self.assertEqual(len(f['reports']),50)
        self.assertEqual({x['region']['status'] for x in f['reports']},{'no_exposure'})
        for kw in [dict(method='unknown'),dict(multiplier=-1.),dict(bound=2.)]:
            with self.assertRaises(ValueError):
                list(stream([],ArrivalQueue(),'A',**kw))
