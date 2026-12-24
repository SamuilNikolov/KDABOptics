from dataclasses import replace
import unittest

import numpy as np

from .gateway_async import asynchronous,pair
from .gateway_demo import demo
from .gateway_fit import contrasts
from .test_gateway_bounds import target_samples
from .test_gateway_fit import opinion,panel


def staggered(shift,when,lag=.5):
    out = []
    for row in target_samples(lag,0.):
        if row.sample.snapshot>=when:
            f = row.sample.fix
            fix = replace(f,point=(f.point[0]+shift,*f.point[1:]))
            row = replace(row,sample=replace(row.sample,fix=fix),offset_m=row.offset_m+shift)
        out.append(row)
    return out


class TestAsync(unittest.TestCase):
    def test_identical_input_demo(self):
        outcomes = {r['case']:r for r in demo()}
        for a,b in [('clock_only','shift_only'),('no_change','cancellation')]:
            self.assertEqual(outcomes[a]['range_m'],outcomes[b]['range_m'])
            self.assertEqual(outcomes[a]['direction'],0)
            self.assertFalse(outcomes[b]['image_agrees'])
        for case in ('two_seconds_earlier','two_seconds_later'):
            self.assertEqual(outcomes[case]['direction'],1)
            self.assertTrue(outcomes[case]['image_agrees'])

    def test_same_column(self):
        samples = staggered(20.,6)
        terms = {}
        k = next(r for r in contrasts([a.sample for a in samples],terms) if r.left==5)
        model = pair(k,k,terms)
        self.assertEqual(model.quadratic,0.)
        self.assertAlmostEqual(model.centre(.5),20.)
        self.assertAlmostEqual(model.centre(0.),0.)
        self.assertEqual(model.cost(.5),model.cost(0.))
        result = asynchronous(samples,opinion(panel(seconds=.5)),12.)
        self.assertEqual(result.direction,0)
        self.assertLessEqual(result.low,0.)
        self.assertGreaterEqual(result.high,20.)

    def test_shift_and_clock_are_separate(self):
        for lag in (.5,-.5):
            event = opinion(panel(seconds=lag))
            for when in (4,8):
                for shift in (50.,-50.):
                    rows = staggered(shift,when,lag)
                    answer = asynchronous(rows,event,12.)
                    self.assertGreater(answer.direction*shift,0.)
                    self.assertLessEqual(answer.low,shift)
                    self.assertGreaterEqual(answer.high,shift)
                    self.assertTrue(answer.image_agrees)
                    self.assertIsNone(asynchronous(rows,event,9.))
                    # Observations delivered after the decision cannot change it.
                    self.assertEqual(answer,asynchronous(rows[:-1],event,12.))

    def test_quadratic_against_grid(self):
        samples = staggered(-25.,8)
        cross = {}
        terms = contrasts([r.sample for r in samples],cross)
        clock = next(k for k in terms if k.left==5.)
        shift = next(j for j in terms if j.left==7.)
        m = pair(clock,shift,cross)
        self.assertAlmostEqual(m.vertex(0.,.8),.5)
        self.assertAlmostEqual(m.centre(.5),-25.)
        ceiling = m.cost(.5)+4.
        low,high,d0,d1 = m.feasible(0.,.8,ceiling)
        for t in np.linspace(0.,.8,81):
            if m.cost(t)<=ceiling:
                self.assertLessEqual(low,t+1.e-7)
                self.assertGreaterEqual(high,t-1.e-7)
            for d in np.arange(-55.,6.):
                q = (clock.precision*(t*clock.rate)**2-2*t*clock.rate*clock.rhs
                     +shift.precision*d*d+2*d*shift.rhs-2*cross[5.,7.]*clock.rate*t*d)
                self.assertAlmostEqual(q,m.cost(t)+shift.precision*(d-m.centre(t))**2)
                if q<=ceiling:
                    self.assertLessEqual(d0,d)
                    self.assertGreaterEqual(d1,d)
        self.assertIsNone(m.feasible(.1,.2,m.cost(.5)-1.))

    def test_missing_link(self):
        rows = staggered(50.,8)
        event = opinion(panel(seconds=.5))
        blind = [replace(r,link=None) for r in rows]
        a = asynchronous(rows,event,12.)
        b = asynchronous(blind,event,12.)
        self.assertTrue(a.image_agrees)
        self.assertFalse(b.image_agrees)
        self.assertEqual((a.low,a.high),(b.low,b.high))
        with self.assertRaises(ValueError):
            asynchronous(rows,event,12.,'unknown',0.)
