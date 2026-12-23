import json
import unittest

import numpy as np

from .arrival import ArrivalQueue
from .span_components import estimate, interval
from .span_component_stream import stream
from .test_rate_stream import inputs


class ComponentTests(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(31)/5
        self.d = np.full(31, 1000.)
        self.r = np.tile([.48,.64,.6],(31,1))
        self.p = self.r*self.d[:,None]

    def run_fit(self,delta):
        return estimate(self.t,self.r,self.p+delta,self.d,self.t,
                        sigma=0.,angle_deg=0.,bound=0.)

    def test_horizontal_offset_cannot_imply_height(self):
        for distance in (-500.,500.):
            a = self.run_fit([.6*distance,.8*distance,10.])
            self.assertAlmostEqual(a['up']['estimate_m'],10.)
            self.assertAlmostEqual(a['depth']['estimate_m'],distance)
            self.assertEqual(interval(a['up'],.01)['sign'],1)
            self.assertEqual(interval(a['up'],.02)['sign'],0)
            self.assertEqual(interval(a['depth'],.2)['sign'],np.sign(distance))
        lateral = self.run_fit([400.,-300.,0.])
        self.assertAlmostEqual(lateral['depth']['estimate_m'],0.)

    def test_extreme_independent_scale_and_angle(self):
        angle = np.radians(.05)
        for s in (-1,1):
            a = np.arctan2(.6,.8)+angle*s
            true = np.outer(self.d*1.15+5.,[.6*np.cos(a),.8*np.cos(a),np.sin(a)])
            r = estimate(self.t,self.r,true,self.d,self.t+.05,sigma=0.,bound=0.)
            for k in ('up','depth'):
                self.assertEqual(interval(r[k],.15)['sign'],0)
                self.assertEqual(interval(r[k],.10)['sign'],1)

    def test_noise_correlation_and_rejections(self):
        a = estimate(self.t,self.r,self.p,self.d,self.t)
        b = estimate(self.t,self.r,self.p,self.d,self.t,rho=0.)
        self.assertGreater(a['up']['noise_m'],b['up']['noise_m'])
        self.assertAlmostEqual(a['up']['clock_m'],1.5)
        for d,e in [(self.d,self.t+.10),(-self.d,self.t),(self.d,self.t-.01)]:
            with self.assertRaises(ValueError):
                estimate(self.t,self.r,self.p,d,e)
        keep = np.r_[0:11,14:31]
        self.assertEqual(estimate(*(x[keep] for x in (self.t,self.r,self.p,self.d,self.t)))
                         ['status'],'insufficient_scale')
        with self.assertRaises(ValueError):
            interval(a['up'],float('nan'))

    def test_stream_requires_optical_scale(self):
        events = inputs()
        for mode in ('assumed_centerline_7L','frontal_span'):
            for event in events:
                if event['kind']=='frame':
                    f = event['data']
                    f['observations'][0]['metric'] = dict(method=mode,range_m=1000.+35.*f['t'],
                                                           ellipsoid_m=0.,enu_m=[0.,1000.+35.*f['t'],0.])
            rows = list(stream(events,ArrivalQueue(),'A'))
            self.assertEqual(len(rows),50)
            json.dumps(rows,allow_nan=False)
            ready = [r for r in rows if r['status']=='ready']
            self.assertTrue(ready)
            for row in ready:
                self.assertEqual(row['bearing_height']['status'],'estimated')
                a = row['span']
                if mode=='frontal_span':
                    self.assertEqual(len(a['stamps_s']),31)
                    self.assertAlmostEqual(a['depth']['estimate_m'],0.,places=5)
                    self.assertAlmostEqual(a['up']['estimate_m'],0.,places=5)
                else:
                    self.assertEqual(a['status'],'insufficient_scale')
