import unittest

import numpy as np

from .age_interval import interval
from .timing_hints import consensus, infer, timing, METHODS, FOLLOWUP
from .timing_hint_trials import schedules, summarize, CASES, EXTRA


class Hints(unittest.TestCase):
    def setUp(self):
        self.t=np.r_[2:7,10:15].astype(float)
        self.v=np.full(10,70.)
        self.keep=np.ones(10,bool)
        self.age=np.r_[np.zeros(5),np.full(5,.6)]
        self.delta=self.v*(.2-self.age)

    def solve(self,method,hints,shift=0.,mask=None):
        return infer(self.delta+shift*(self.t>8.),self.v,self.t,
                     self.keep if mask is None else mask,hints,method)

    def test_clock_and_displacement(self):
        for shift in (-40.,0.,40.):
            h=self.solve('hint',self.age,shift)
            self.assertAlmostEqual(h.lower,shift-3.5)
            self.assertAlmostEqual(h.upper,shift+3.5)
            self.assertTrue(h.classify()[{-40:'behind',0:'inside',40:'ahead'}[shift]])

    def test_no_future_and_dropouts(self):
        h=self.solve('hint',np.nan)
        self.assertAlmostEqual(h.lower,-42.)
        self.assertAlmostEqual(h.upper,14.)
        self.assertTrue(h.classify()['unresolved'])
        masked=self.age.copy()
        masked[-2:]=np.nan
        self.assertTrue(self.solve('hint',masked).classify()['inside'])
        for mode in METHODS+FOLLOWUP:
            for m in (self.t>=5.,self.t<=11.):
                r=self.solve(mode,self.age,mask=m)
                self.assertTrue(r.classify()['missing'])
                self.assertFalse(r.classify()['conflict'])

    def test_guard_discards_near_zero(self):
        self.assertTrue(self.solve('hint',0.).classify()['behind'])
        for reading in (0.,.05,np.nan):
            self.assertTrue(self.solve('guard',reading).classify()['unresolved'])
        self.assertTrue(self.solve('guard',.051).classify()['unresolved'])

    def test_consensus(self):
        a=np.array([0.,3.,2.,100.,np.nan])
        lo,hi=consensus(a,a,np.isfinite(a),margin=2.)
        self.assertEqual((lo,hi),(1.,2.))
        # Two disjoint hypotheses must not collapse to the narrower one.
        lo,hi=consensus([0.,0.,20.],[0.,20.,20.],True,margin=0.)
        self.assertEqual((lo,hi),(0.,20.))
        lo,hi=consensus([0.,10.,20.],[0.,10.,20.],True,margin=0.)
        self.assertTrue(np.isnan(lo) and np.isnan(hi))

    def test_consensus_random_exhaustive(self):
        rng=np.random.default_rng(342)
        for k in range(3,7):
            a=rng.integers(-20,20,(50,k))
            b=a+rng.integers(0,25,a.shape)
            mask=rng.random(a.shape)>.15
            low,high=consensus(a,b,mask,margin=1.)
            for i in range(len(a)):
                xs=np.arange(-25,50)
                votes=((a[i]-1<=xs[:,None])&(xs[:,None]<=b[i]+1)&mask[i]).sum(axis=1)
                valid=xs[votes>=mask[i].sum()-1]
                if mask[i].sum()<3 or not len(valid):
                    self.assertTrue(np.isnan(low[i]) and np.isnan(high[i]))
                else:
                    self.assertEqual((low[i],high[i]),(min(valid),max(valid)))

    def test_empty_intersection_not_a_clear(self):
        a=self.age.copy()
        a[-5:]=np.linspace(0.,.8,5)
        r=self.solve('hint_overlap',a)
        self.assertTrue(r.classify()['conflict'])
        self.assertFalse(r.classify()['missing'])
        self.assertFalse(r.classify()['inside'])

    def test_same_as_reference_median(self):
        rng=np.random.default_rng(17)
        d=rng.normal(0.,12.,(50,10))
        v=rng.uniform(8.,80.,d.shape)
        keep=rng.random(d.shape)>.1
        hints=rng.uniform(0.,.8,d.shape)
        hints[rng.random(d.shape)>.4]=np.nan
        lo,hi=interval(d,v,self.t,keep,*timing(hints,.05))
        r=infer(d,v,self.t,keep,hints,'hint')
        np.testing.assert_allclose(r.lower,lo,atol=1.e-9)
        np.testing.assert_allclose(r.upper,hi,atol=1.e-9)

    def test_audit_only(self):
        result=self.solve('hint',self.age)
        good=summarize(result,np.array(False))
        bad=summarize(result,np.array(True))
        self.assertEqual(good['positive']+good['negative'],2)
        self.assertEqual(bad['positive']+bad['negative'],0)
        self.assertEqual(bad['suspect_hits'],2)
        self.assertEqual(bad['eligible'],good['eligible'])

    def test_profiles(self):
        t=np.tile(self.t,(256,1))
        rows={c:(a,h) for c,a,h in schedules(t,np.full((256,1),.6))}
        self.assertEqual(set(rows),set(CASES+EXTRA))
        for a,h in rows.values():
            self.assertTrue((a[:,:5]==0.).all() and np.isnan(h[:,:5]).all())
            self.assertTrue(((a>=0.)&(a<=.8)).all())
            self.assertTrue((np.diff(t-a,axis=1)>0.).all())
        for c in ('half','under','over','outlier','reset','stuck','partial_reset'):
            np.testing.assert_equal(rows['jitter'][0],rows[c][0])
        np.testing.assert_equal(rows['fixed'][0],rows['fixed_reset'][0])
        self.assertTrue(((rows['burst'][0]>0.).sum(axis=1)==2).all())

    def test_invalid(self):
        for mode,hints in [('wrong',0.),('guard',-.1),('hint',np.inf)]:
            with self.assertRaises(ValueError):
                self.solve(mode,hints)
        with self.assertRaises(ValueError):
            consensus([3.,4.,1.],[0.,4.,1.],True)
        with self.assertRaises(ValueError):
            infer(self.delta,self.v,self.t[::-1],self.keep,self.age,'point')
