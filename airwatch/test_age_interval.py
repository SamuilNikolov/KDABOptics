import unittest
import numpy as np

from .age_interval import bounds, decisions, interval
from .age_trials import count, pair_counts
from .pixel_audit import matched
from .strip_motion import compare
from .test_pixel_pair import FakeLens, detection


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.t=np.array([2.,3.,4.,5.,6.,10.,11.,12.,13.,14.])
        self.v=np.full(10,60.)
        self.d=self.v*.25-36.*(self.t>=8.)
        self.ok=np.ones(10,bool)

    def check(self,mode,obs=None):
        return interval(self.d,self.v,self.t,self.ok,*bounds(mode,obs))

    def test_point(self):
        lo,hi=self.check('point')
        np.testing.assert_almost_equal([lo,hi],[-36.,-36.])
        self.assertTrue(decisions(lo,hi)['behind'])

    def test_unknown_and_logged(self):
        lo,hi=self.check('unknown')
        np.testing.assert_almost_equal([lo,hi],[-36.,12.])
        self.assertTrue(decisions(lo,hi)['unresolved'])
        lo,hi=self.check('ms050',.6)
        np.testing.assert_almost_equal([lo,hi],[-3.,3.])
        self.assertTrue(decisions(lo,hi)['inside'])

    def test_early_window_unchanged(self):
        lo,hi=interval(self.d,self.v,self.t,self.ok,.6,.6)
        np.testing.assert_almost_equal([lo,hi],[0.,0.])
        self.assertAlmostEqual(float(compare(self.d,self.v,self.t,self.ok)[1]),-36.)

    def test_support(self):
        self.ok[:3]=False
        a,b=self.check('unknown')
        self.assertTrue(decisions(a,b)['missing'])
        self.assertEqual(count(np.array([a]),np.array([b]),np.array([False]))['scored'],0)

    def test_exact_threshold(self):
        d=decisions([-20,20,-25,-19,0,np.nan],[-20,40,-19,19,20,np.nan])
        np.testing.assert_equal(sum(row.astype(int) for row in d.values()),np.ones(6))
        self.assertEqual(d['unresolved'].sum(),2)
        self.assertEqual(d['ahead'].sum(),1)
        self.assertEqual(d['behind'].sum(),1)

    def test_bounds(self):
        with self.assertRaises(ValueError):
            bounds('ms050')
        with self.assertRaises(ValueError):
            bounds('ms200',-10)
        with self.assertRaises(ValueError):
            interval(self.d,self.v,self.t,self.ok,.5,.1)
        a,b=bounds('ms050',np.array([-.04,.84]))
        np.testing.assert_allclose([a,b],[[0.,.79],[.01,.8]])

    def test_mixed_is_not_a_hit(self):
        lo=np.array([0.,0.,0.])
        r=count(lo,lo,np.array([False,True,False]))
        self.assertEqual(r['scored'],3)
        self.assertEqual(r['ahead_hits'],2)
        self.assertEqual(r['behind_hits'],2)

    def test_width_is_not_accuracy(self):
        r=count(np.array([-40.,-8.,2.]),np.array([40.,9.,16.]),np.zeros(3,bool))
        self.assertEqual(r['covers_shift'],2)
        self.assertEqual(r['all_within_10m'],1)
        self.assertEqual(r['midpoint_within_10m'],3)

    def test_pair_audit(self):
        p=detection([100.,0.,0.])
        bad=detection([100.,0.,55.])
        a=FakeLens([0,0,0]),[(i/30.,p) for i in range(5)],{}
        b=FakeLens([0,10,0]),[],dict(samples=[
            dict(slot=0,detections=[bad,p]),dict(slot=1,detections=[p,p]),
            dict(slot=2,detections=[bad]),dict(slot=6,detections=[p])])
        self.assertEqual(pair_counts(a,b,matched(a,b)),
                         dict(primary=5,no_pair=3,ambiguous=1,unique=1))
