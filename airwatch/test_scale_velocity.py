import math
import unittest

import numpy as np

from .scale_velocity import Votes,nearest,residuals


def fit(span=None):
    return dict(track=1,status='estimated',rate_rad_s=[.02,0.],ray_enu=[0.,1.,0.],
                eye_enu=[0.,0.,0.],span_m=span)


class ScaleVelocityTests(unittest.TestCase):
    def test_stream_extension_keeps_old_fields(self):
        from .test_rate_stream import inputs
        from .rate_stream import ArrivalQueue,stream
        original = list(stream(inputs(),ArrivalQueue(),'A'))
        extended = list(stream(inputs(),ArrivalQueue(),'A',extended=True))
        for a,b in zip(original,extended,strict=True):
            self.assertEqual(a,{k:b[k] for k in a})
            self.assertIsNone(b['scale_conflict'])
        self.assertEqual(extended[26]['ray']['status'],'discrepancy')
        self.assertEqual(extended[26]['segment']['status'],'no_scale')

    def test_scale_conflict(self):
        from .rate_stream import Votes as Stream
        stream = Stream(5,1.,2.,extended=True)
        for t in (0.,.2,.4):
            row = stream.emit('A',(t,[0.,1150.,0.],[23.,0.,0.]),fit(1000.),t+.6)
        self.assertTrue(row['scale_conflict'])
        self.assertEqual(row['span']['status'],'discrepancy')
        self.assertEqual(row['segment']['status'],'below_threshold')
        self.assertTrue(row['free']['profiled'])

    def test_profile_positive_distances_only(self):
        for d,w,lo,hi,expected in [
                ([10,3],[.01,0],0,math.inf,[0,3]),
                ([-10,3],[.01,0],0,math.inf,[-10,3]),
                ([10,3],[0,0],100,500,[10,3]),
                ([10,3],[.01,0],100,500,[5,3]),
                ([10,3],[.01,0],1200,2000,[-2,3])]:
            np.testing.assert_allclose(nearest(d,w,lo,hi),expected)
        with self.assertRaises(ValueError):
            nearest([1,2],[0,0],-1,10)

    def test_reported_range_can_mask_speed(self):
        row = residuals(fit(1000.),[0,1150.,0],[23.,0.,2.])
        np.testing.assert_allclose(row['reported'],[0.,2.])
        np.testing.assert_allclose(row['span'],[3.,2.])
        np.testing.assert_allclose(row['midpoint'],[1.5,2.])
        np.testing.assert_allclose(row['segment'],[0.,2.])
        np.testing.assert_allclose(row['free'],[0.,2.])
        # A moved report ray can mix range rate into an apparent lateral discrepancy.
        q = residuals(fit(),[25.,1000.,0],[20.,100.,0.])
        self.assertGreater(abs(q['reported'][0]),2.)
        self.assertLess(abs(q['ray'][0]),.01)
        self.assertEqual(set(q),{'reported','ray','free'})

    def test_independent_vote_resets(self):
        engine = Votes()
        def push(t,sample):
            return engine.push(t,sample,[0.,1000.,0.],[20.,0.,2.])
        push(0.,fit(1000.))
        push(.2,fit(1000.))
        self.assertEqual(push(.4,fit(1000.))['span'][1],2.)
        self.assertEqual(push(.6,fit())['free'][1],2.)
        self.assertIsNone(push(.8,fit(1000.))['span'][1])
        self.assertIsNone(push(1.2,fit())['free'][1])
        self.assertEqual(push(1.4,dict(status='no_link')),{})
        with self.assertRaises(ValueError):
            push(1.4,fit())
