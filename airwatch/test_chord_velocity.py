import unittest

import numpy as np

from .chord_velocity import Observer,bisector,compare,weights


class ChordTests(unittest.TestCase):
    def test_arbitrary_motion_and_unequal_ranges(self):
        t = np.arange(21)*.2+np.sin(np.arange(21))*.01
        p = np.array([35.,940.,30.])
        v = np.array([33.,75.,-2.])
        a = np.array([2.,-.8,.3])
        end = p+v*t[-1]+.5*a*t[-1]**2
        lo,hi = np.linalg.norm(p),np.linalg.norm(end)
        first,last = p/lo,end/hi
        d = .5*(lo+hi)
        speeds = v+t[:,None]*a
        r = compare(t,speeds,first,last,d+150.,d)
        np.testing.assert_allclose(r['span'],0.,atol=1.e-10)
        np.testing.assert_allclose(r['free'],0.,atol=1.e-10)
        self.assertGreater(np.linalg.norm(r['ray']),1.)
        offset = np.array([-5.,3.,-2.])
        s = compare(t,speeds+offset,first,last,d,d)
        np.testing.assert_allclose(s['span'],bisector(first,last)@offset,atol=1.e-10)

    def test_free_scale_and_span_bounds(self):
        t = [0.,.2]
        first = [0.,1.,0.]
        last = [np.sin(.01),np.cos(.01),0.]
        v = np.tile((np.array(last)-first)*5000.,(2,1))
        r = compare(t,v,first,last,1400.,1180.)
        for k in ('span20','free'):
            np.testing.assert_allclose(r[k],0.,atol=1.e-10)
        self.assertGreater(np.linalg.norm(r['span10']),2.)
        self.assertGreater(np.linalg.norm(r['segment']),8.)
        self.assertEqual(compare(t,v,first,[0.,-1.,0.]),{})
        with self.assertRaises(ValueError):
            weights([0.,.5])

    def test_no_stale_support(self):
        engine = Observer()
        for i in range(44):
            t = i/5.
            e = dict(t=t,available_s=t+.5,status='estimated',ray_enu=[0.,1.,0.],
                     eye_enu=[0.,0.,0.],track=1,span_m=None if i==0 else 1000.)
            r = engine.push(t,e,[0.,1150.,0.],None if i==26 else [5.,10.,0.],int(i>=38))
            if i==5:
                self.assertEqual(set(r[5]),{'free','ray'})
            if i==20:
                self.assertEqual(set(r),{5,10,20})
            if 26<=i<=30 or 38<=i<=42:
                self.assertEqual(r,{})
            if i==43:
                np.testing.assert_allclose(r[5]['span'],[5.,0.])
