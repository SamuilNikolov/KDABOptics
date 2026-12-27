import copy
import json
import unittest

import numpy as np

from . import image_epoch as m
from . import image_epoch_results as stats
from .image_epoch_stream import Reader,demo,replay


class EpochTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = m.validate(json.loads(m.MODEL.read_text()))

    def test_ordered_frames(self):
        c = np.array([[.06,.1],[.1,.6],[.14,.17],[.1,.16]])
        lengths = np.array([3,1],np.uint16)
        index,ok = m.nearest(c,lengths,np.array([0,0,0,1]),np.full(4,.1),
                             np.array([.3,.6,.09,.2]))
        self.assertEqual(ok.tolist(),[True,True,False,True])
        self.assertEqual(index.tolist(),[0,1,0,3])

    def test_future_missing_or_outside(self):
        _,ok = m.nearest(np.array([[.5,.51]]),np.array([1]),np.zeros(4,int),
                         np.array([np.nan,.52,.57,.433]),np.array([1.,.51,1.,1.]))
        self.assertEqual(ok.tolist(),[False,False,False,True])

    def test_invalid_schedule(self):
        for c in ([[.5,.4]],[[.5,.5],[.5,.6]],[[.6,.6],[.4,.4]]):
            with self.assertRaises(ValueError):
                m.nearest(np.array(c),np.array([len(c)]),np.array([0]),np.array([.5]),np.array([1.]))

    def test_clock(self):
        row = np.zeros((1,19))
        row[0,[1,8,9,10,12,13,14]] = [6.,5.,2.,1.,-.15,.30,1.]
        for name,t in [('ideal',2.),('api',6.),('pulse',5.),('ms50',2.05),('bias',1.9),
                       ('coarse',2.),('jump',2.35)]:
            self.assertAlmostEqual(m.measurement(row,name)[0][0],t)
        self.assertTrue(np.isnan(m.measurement(row,'loss')[0][0]))

    def test_calibration(self):
        bad = copy.deepcopy(self.spec)
        bad['cuts']['loss']['ray'][m.BUDGETS[0]] = np.nan
        with self.assertRaises(ValueError):
            Reader(bad)
        with self.assertRaises(ValueError):
            Reader(self.spec,'bogus')

    def test_paired_displacement(self):
        for lag in (0.,2.8,4.8):
            for amount in (55.,-55.):
                result = replay(Reader(self.spec),demo(amount,lag))
                self.assertEqual(result['release_s'],6.6)
                self.assertAlmostEqual(result['exposure_s'],6.-lag)
                self.assertAlmostEqual(result['displacement_m'],amount)
            self.assertIsNone(replay(Reader(self.spec),demo(0.,lag)))

    def test_no_api_fallback(self):
        self.assertIsNone(replay(Reader(self.spec),demo(-110.,2.8,True)))

    def test_invalid_bearings(self):
        r = Reader(self.spec)
        o = [1.,0.,0.,1]
        for bad in (o[:3]+[.5],[1.,.01,0.,1],o[:3]+[0]):
            with self.assertRaises(ValueError):
                r.frame(0.,0.,[bad])
        with self.assertRaises(ValueError):
            r.frame(0.,0.,[o,o])
        r.frame(0.,0.,[o])
        with self.assertRaises(ValueError):
            r.frame(.2,0.,[o])

    def test_no_late_rematch(self):
        r = Reader(self.spec)
        obj = [[0.,1.,0.,1]]
        r.frame(.03,0.,[])
        r.report(.2,0.,.03,[0.,500.,0.],[40.,0.,0.])
        r.frame(.4,.03,obj)
        r.frame(1.1,1.,obj)
        r.report(1.2,1.,1.,[70.,500.,0.],[40.,0.,0.])
        self.assertIsNone(r.first)

    def test_track_break(self):
        for replacement in ([],[[0.,1.,0.,2]],[[0.,1.,0.,1],[0.,1.,0.,2]]):
            r = Reader(self.spec)
            r.frame(.1,0.,[[0.,1.,0.,1]])
            r.report(.2,0.,0.,[0.,500.,0.],[40.,0.,0.])
            r.frame(1.1,1.,replacement)
            r.report(1.2,1.,1.,[70.,500.,0.],[40.,0.,0.])
            self.assertIsNone(r.first)

    def test_radial(self):
        r = Reader(self.spec,method='ray')
        r.frame(.1,0.,[[0.,1.,0.,1]])
        r.report(.2,0.,0.,[40.,500.,0.],[1.,40.,0.])
        self.assertIsNone(r.first)

    def test_bad_order(self):
        r = Reader(self.spec)
        r.report(.2,0.,0.,[0.,500.,0.],[40.,0.,0.])
        for release,api in ((.1,.1),(.3,0.),(.4,.5)):
            with self.assertRaises(ValueError):
                r.report(release,api,0.,[0.,500.,0.],[40.,0.,0.])
        with self.assertRaises(ValueError):
            r.frame(.2,.1,[])

    def test_first_never_replaced_using_labels(self):
        x = np.array([0.,50.,60.])
        screen = (np.ones(3,bool),x,x)
        entry = stats.first(2,np.array([0,0,0]),screen,np.array([False,True,True]),
                            x,'agreement',1.,np.array([0.,1.,2.]))
        self.assertEqual(entry['issued'].tolist(),[True,False])
        self.assertEqual(entry['verified'].tolist(),[False,False])
        self.assertEqual(entry['point'].tolist(),[50.,0.])

    def test_control_exclusion(self):
        arm = dict(issued=np.ones(2,bool),verified=np.ones(2,bool),truth=np.array([35.,40.]),
                   point=np.array([39.,50.]),time=np.array([1.,1.]),eligible=np.ones(2,bool))
        out = stats.outcomes([dict(issued=np.array([True,False])),arm,arm])
        self.assertEqual(out['forward']['supported'].tolist(),[False,True])
        self.assertFalse(out['forward']['precise'].any())
        self.assertFalse(out['backward']['correct'].any())
