import itertools
import math
import unittest

import numpy as np

from sitegeo import llh
from .integrity import Feed, Integrity, bottleneck, stream, residual


def observation(i,x):
    ray = np.array([x,1000.,0.])
    return dict(track=i,eye_enu=[0.,0.,0.],ray_enu=ray/np.linalg.norm(ray),
                metric=None,visual_model=None)


def packet(t,x):
    return dict(t=t,enu=np.array([x,1000.,0.]))


def pair(c,t,a=-4,b=4):
    return c.frame(t,[observation(1,-4),observation(2,4)],
                   dict(A=packet(t,a),B=packet(t,b)))


def established():
    c = Integrity()
    for i in range(4):
        checks,scene = pair(c,i*.2)
    return c


class TestIntegrity(unittest.TestCase):
    def test_cold_ambiguity(self):
        c = Integrity()
        for i in range(10):
            checks = c.step(.2*i,[observation(1,0)],dict(A=packet(.2*i,0),B=packet(.2*i,1)))
            self.assertEqual(checks[0]['status'],'ambiguous')
            self.assertIsNone(checks[0]['report_id'])

    def test_swap_vs_joint_shift(self):
        for a,b,expected in [(4,-4,'identity_conflict'),(30,38,'set_mismatch')]:
            c = established()
            for t in (.8,1.,1.2):
                checks,scene = pair(c,t,a,b)
            self.assertEqual([r['report_id'] for r in checks],['A','B'])
            self.assertEqual(scene['status'],expected)
            if a==4:
                self.assertTrue(all(r['status']=='ambiguous' for r in checks))
                self.assertLess(scene['best_worst_deg'],1.e-5)

    def test_gap_and_track_expiration(self):
        c = established()
        for t in (.8,1.,1.2,1.4):
            checks,scene = c.frame(t,[observation(1,-4)],{})
        self.assertEqual(scene['status'],'report_gap')
        self.assertEqual(checks[0]['status'],'report_gap')
        checks,scene = pair(c,2.3,4,-4)
        self.assertEqual(scene['status'],'no_lock')
        self.assertTrue(all(r['report_id'] is None for r in checks))

    def test_radial_and_attributes(self):
        o = observation(1,0)
        o.update(metric=dict(enu_m=[0,1000,0],range_m=1000,ellipsoid_m=llh([0,1000,0])[2]),
                 visual_model='DA42',rate=dict(speed_mps=42.,climb_mps=1.),
                 attitude=dict(heading_deg=359.))
        c = Integrity()
        for i in range(6):
            p = dict(t=.2*i,enu=np.array([0.,1300.,0]),heading_deg=1.,model='DA62',
                     ground_speed_mps=38.,vertical_speed_mps=1.)
            r = c.step(.2*i,[o],{'x':p})[0]
        self.assertEqual(r['status'],'conditional_range_mismatch')
        self.assertEqual(r['residual']['heading_deg'],-2.)
        self.assertEqual(r['residual']['range_m'],-300.)
        self.assertFalse(r['residual']['model_match'])
        self.assertEqual(r['residual']['ground_speed_mps'],4.)
        self.assertEqual(r['residual']['vertical_speed_mps'],0.)
        self.assertNotIn('pitch_deg',r['residual'])

    def test_signed_cross_track(self):
        r = residual(observation(1,0),dict(enu=np.array([7,1000,-2])),.42)
        self.assertEqual((r['report_right_m'],r['report_up_m']),(7.,-2.))
        self.assertNotIn('range_m',r)

    def test_packets_cannot_be_reused(self):
        feed = Feed()
        lon,lat,h = llh([0,1000,0])
        row = dict(id='x',lon=float(lon),lat=float(lat),h=float(h),t=1.)
        for bad in [dict(model=5),dict(heading_deg=math.inf),dict(ground_speed_mps=-1)]:
            with self.assertRaises(ValueError):
                feed.add(dict(row,**bad))
        feed.add(row)
        self.assertFalse(feed.snapshot(.99))
        self.assertFalse(feed.snapshot(1.1))
        frames = [dict(epoch=1,t=1+i*.01,observations=[observation(1,0)]) for i in range(6)]
        self.assertTrue(all(not f['integrity'][0]['report_id'] for f in stream(frames,feed)))
        for i in range(1,6):
            feed.add(dict(row,t=1+.2*i))
        frames = [dict(epoch=i//4,t=1+i*.2,observations=[observation(1,0)]) for i in range(6)]
        out = list(stream(frames,feed))
        self.assertEqual(out[3]['integrity'][0]['report_id'],'x')
        self.assertIsNone(out[4]['integrity'][0]['report_id'])

    def test_assignment_against_exhaustive(self):
        rand = np.random.default_rng(82)
        for m,n in [(1,5),(2,2),(3,4),(4,5)]:
            cost = rand.random((m,n))
            oracle = min(max(cost[i,k] for i,k in enumerate(keys))
                         for keys in itertools.permutations(range(n),m))
            self.assertEqual(bottleneck(cost),oracle)

    def test_reject_bad_times_and_duplicates(self):
        c = Integrity()
        o = observation(1,0)
        with self.assertRaises(ValueError):
            c.step(1.,[o,o],{})
        with self.assertRaises(ValueError):
            c.step(1.,[o],{'a':packet(2.,0)})
        c.step(1.,[],{})
        with self.assertRaises(ValueError):
            c.step(1.,[],{})
