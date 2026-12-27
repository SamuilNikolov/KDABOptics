import unittest

import numpy as np

from .freshness_trials import draw
from .gap_results import agreement
from .gap_trials import FIRST,design,blackout,move,clock
from .queue_support import Clock,Evidence,density,support
from .station_gap import Gap
from .station_repair import Repair


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.gap = Gap(3.9,4.24,20.,True)
        self.times = np.arange(14)*.5
        self.background = [(t+.001,t) for t in np.arange(0.,8.,.05) if t<3.93 or t>=4.24]

    def receipts(self,d):
        return [(v+.01,v) for t in self.times for v in [t+d*(t>=4.)]]

    def test_contact_and_origin(self):
        t = self.receipts(.25)
        a = support(self.gap,t,6.)
        self.assertGreater(a.probability(.5),.95)
        self.assertLess(abs(a.lag-.25),.015)
        self.assertLess(support(self.gap,self.receipts(0.),6.).probability(.5),.05)
        b = support(Gap(203.9,204.24,20.,True),[(r+200.,s+200.) for r,s in t],206.)
        self.assertAlmostEqual(a.lag,b.lag)
        self.assertAlmostEqual(a.odds,b.odds)
        self.assertEqual(a,support(self.gap,t+[(6.1,4.05)],6.))
        self.assertIsNone(support(self.gap,t,4.25))

    def test_alias_is_unidentifiable(self):
        missing = [pair for pair in self.receipts(0.) if pair[1]!=4.]
        shifted = self.receipts(.5)
        g = Gap(3.9,4.49,20.,True)
        self.assertEqual(support(g,missing,6.),support(g,shifted,6.))
        self.assertGreater(density(.5),density(1.))

    def test_freezing_and_legacy_parity(self):
        a = Clock(5.)
        old = Repair(5.,'repair')
        veto = Repair(5.,'supported')
        for epoch in (1.,2.,3.,4.6,5.1,6.):
            args = (epoch,epoch+.1,self.background,self.receipts(.25))
            row = a.update(*args)
            self.assertEqual(row['naive'],old.update(*args))
            self.assertEqual(row['veto'],veto.update(*args))
            if epoch<4.:
                self.assertFalse(any(row.values()))
        self.assertGreater(row['firm'],.2)
        self.assertLess(row['skeptical'],row['mean'])
        with self.assertRaises(ValueError):
            a.update(*args)
        with self.assertRaises(ValueError):
            Evidence(1.,.4).probability(1.)

    def test_combined_decision_charges_later_time(self):
        a = np.array([1.,1.,0.,1.,18.,21.,40.,1.])
        b = np.array([1.,1.,0.,4.,28.,26.,40.,1.])
        self.assertEqual(agreement(a,b)[3],4.)
        self.assertEqual(agreement(a,b,True)[4],18.)
        b[1:3] = (0.,1.)
        np.testing.assert_array_equal(agreement(a,b)[:5],[1.,0.,1.,4.,28.])
        self.assertFalse(agreement(a,np.zeros(8)).any())
        b[4] *= -1.
        self.assertFalse(agreement(a,b).any())

    def test_drop_receipts_before_join(self):
        name = 'cross_40_750'
        scene = draw(name,FIRST,None,None)
        change,_ = clock(name,FIRST)
        _,_,_,_,receipts = blackout(scene,name,FIRST,change,.5)
        self.assertTrue(receipts)
        self.assertFalse(any(change<=t<change+.5 for _,t in receipts))
        self.assertEqual(len(set(design(i) for i in range(FIRST,FIRST+12))),12)
        with self.assertRaises(ValueError):
            move(dict(point=np.zeros((1,3))),[1,2],{1:0,2:0},[0.,0.])
