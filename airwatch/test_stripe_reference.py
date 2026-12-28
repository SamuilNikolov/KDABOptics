import unittest

import numpy as np

from .check_stripe import check
from .flare_ruler import Measure
from .stripe_reference import Stripe,bright,compare
from .stripe_trials import trial
from .surface_reference import Observation


class StripeTests(unittest.TestCase):
    def setUp(self):
        self.m=Measure(-.01,56.,67,np.array([[300.,75.,60.],[510.,75.,60.]]))
        self.t=np.r_[np.linspace(-.65,-.03,20),np.linspace(.7,1.1,9)]
        self.data={i:Stripe(Observation(np.full(2,-.4+max(-t,0.)),.38),.94)
                   for i,t in enumerate(self.t)}

    def image(self,*positions):
        im=np.full((180,960,3),120,np.uint8)
        y=np.arange(len(im))[:,None]-self.m.border(np.arange(960))
        for pos in positions:
            im[np.abs(y-pos)<2.]=220
        return im

    def result(self):
        return compare(self.data,self.t,range(20),range(20,29))

    def test_bright(self):
        self.assertAlmostEqual(bright(self.image(48.),self.m),48.,delta=.7)
        self.assertIsNone(bright(self.image(),self.m))
        self.assertIsNone(bright(self.image(47.,66.),self.m))
        self.assertIsNone(bright(self.image(52.)[:89],self.m))
        with self.assertRaises(ValueError):
            bright(self.image(52.)[:,:720],self.m)

    def test_contradiction(self):
        self.assertEqual(len(self.result()[2]),20)
        for i in range(20,29):
            self.data[i]=Stripe(Observation(np.full(2,-.5),.38),1.05)
        a,b,h,fit=self.result()
        self.assertEqual(a.status,'accepted')
        self.assertEqual(b.status,'switch')
        self.assertFalse(h)
        self.assertIsNone(fit)

    def test_missing(self):
        self.data[2]=Stripe(self.data[2].pavement,None)
        self.assertEqual(len(self.result()[2]),19)
        self.assertNotIn(2,self.result()[2])
        for i in range(20,25):
            self.data[i]=Stripe(self.data[i].pavement,None)
        a,b,h,fit=self.result()
        self.assertEqual(a.status,'accepted')
        self.assertEqual(b.status,'sparse')
        self.assertFalse(h)
        self.assertIsNone(fit)

    def test_only_shared_points(self):
        for i in range(20,23):
            self.data[i]=Stripe(Observation(self.data[i].pavement.tire_offset,.55),.94)
        for i in range(23,26):
            self.data[i]=Stripe(self.data[i].pavement,None)
        a,b,h,fit=self.result()
        self.assertEqual((a.status,b.status),('accepted','accepted'))
        self.assertFalse(h)
        self.assertIsNone(fit)

    def test_blind(self):
        for case,status in [('joint','switch'),('shared','accepted'),('missing','sparse')]:
            a,b,fit,_,points=trial(4010,case)
            self.assertEqual(a.status,'accepted')
            self.assertEqual(b.status,status)
            self.assertEqual(bool(points),fit is not None)
            self.assertEqual(bool(points),case=='shared')

    def test_tables(self):
        self.assertEqual(check(),18)
