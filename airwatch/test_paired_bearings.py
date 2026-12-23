import json
import unittest

import numpy as np

from .paired_bearings import Bearing,compare,locate


def normalized(x):
    return x/np.linalg.norm(x)


class BearingTests(unittest.TestCase):
    def test_exact_location_and_shift(self):
        target = np.array([-1000.,300.,80.])
        eyes = [np.array([42.,60.,30.]),np.array([10.,90.,30.])]
        a,b = [Bearing(x,normalized(target-x),0.) for x in eyes]
        loc = locate(a,b)
        self.assertEqual(loc['status'],'bounded')
        result = compare(loc,target+150.*a.ray,3.)
        r = result['components']['forward']
        self.assertAlmostEqual(r['low_m'],147.,places=4)
        self.assertAlmostEqual(r['high_m'],153.,places=4)
        self.assertEqual(r['sign'],1)
        x = compare(locate(b,a),target)
        for v in x['components'].values():
            self.assertEqual(v['sign'],0)
        self.assertEqual(result['components']['east']['sign'],-1)

    def test_degenerate_geometry_and_skew(self):
        a = Bearing([0.,0.,0.],[0.,1.,0.],.05)
        x = locate(a,a)
        self.assertEqual(x['status'],'unbounded')
        self.assertIsNone(x['projections_m']['forward'][1])
        json.dumps(compare(x,[0.,900.,0.]),allow_nan=False)
        b = Bearing([1.,0.,10.],[-1.,0.,0.],.05)
        self.assertEqual(locate(a,b)['status'],'inconsistent')
        c = Bearing([0.,5.,0.],[0.,-1.,0.],0.)
        self.assertEqual(locate(a,c)['status'],'bounded')
        with self.assertRaises(ValueError):
            locate(Bearing([0.]*3,[1.]*3,.1),a)
        with self.assertRaises(ValueError):
            compare(x,[1.]*3,-1.)

    def test_contains_every_admissible_point(self):
        rng = np.random.default_rng(12525)
        for _ in range(300):
            p = rng.uniform(-5000.,5000.,3)
            cameras = []
            for i in range(2):
                eye = rng.uniform(-100.,100.,3)
                error = rng.uniform(0.,1.5)
                direction = normalized(p-eye-error*normalized(rng.normal(size=3)))
                side = normalized(np.cross(direction,rng.normal(size=3)))
                angle = rng.uniform(.001,.35)
                u = normalized(direction+side*np.tan(np.radians(angle)))
                cameras.append(Bearing(eye,u,angle,error))
            loc = locate(*cameras)
            self.assertNotEqual(loc['status'],'inconsistent')
            for a in compare(loc,p+normalized(rng.normal(size=3)),1.)['components'].values():
                self.assertEqual(a['sign'],0)

    def test_depth_conditioning(self):
        def width(baseline):
            a = Bearing([0.]*3,[0.,1.,0.],.02)
            b = Bearing([baseline,0.,0.],normalized(np.array([-baseline,2000.,0.])),.02)
            r = compare(locate(a,b),[0.,2150.,0.],5.)['components']['forward']
            return r['sign'],r['low_m'],r['high_m']
        self.assertEqual(width(.5)[0],0)
        self.assertEqual(width(10.)[0],0)
        self.assertEqual(width(50.)[0],1)
        self.assertGreater(width(100.)[1],width(50.)[1])
