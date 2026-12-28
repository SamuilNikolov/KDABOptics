import unittest

import numpy as np

from .flare_ruler import Measure
from .surface_reference import Observation,trough,confirm
from .surface_trials import trial


class Surface(unittest.TestCase):
    def setUp(self):
        self.measure=Measure(.01,44.,75,np.array([[300.,75.,60.],[510.,75.,60.]]))
        self.times=np.r_[np.linspace(-.65,-.03,20),np.linspace(.7,1.1,9)]
        self.app=range(20)
        self.roll=range(20,29)
        self.data={i:Observation(np.full(2,-.4+max(-t,0.)),.40) for i,t in enumerate(self.times)}

    def image(self,*offsets):
        a=np.full((180,960,3),125,np.uint8)
        for d in offsets:
            coords=np.arange(len(a))[:,None]-self.measure.border(np.arange(960))
            a[abs(coords-d)<4.]=60
        return a

    def read(self):
        return confirm(self.data,self.times,self.app,self.roll)

    def test_band(self):
        self.assertAlmostEqual(trough(self.image(20.),self.measure),20.,delta=.8)
        self.assertIsNone(trough(self.image(20.,46.),self.measure))
        self.assertIsNone(trough(self.image(),self.measure))
        with self.assertRaises(ValueError):
            trough(self.image()[:,:640],self.measure)

    def test_switch_before_any_height(self):
        self.assertEqual(self.read().status,'accepted')
        for i in self.roll:
            self.data[i]=Observation(np.full(2,-.5),.5)
        result=self.read()
        self.assertEqual(result.status,'switch')
        self.assertAlmostEqual(result.gap_change_m,.1)
        self.assertFalse(result.heights)
        self.assertIsNone(result.fit)

    def test_bad_frames_never_released(self):
        self.data[1]=None
        self.data[2]=Observation(np.zeros(2),None)
        self.data[3]=Observation(np.zeros(2),.90)
        result=self.read()
        self.assertEqual(result.status,'accepted')
        self.assertEqual(len(result.heights),17)
        self.assertFalse(set(result.heights)&{1,2,3})
        for i in range(20,25):
            self.data[i]=None
        self.assertEqual(self.read().status,'sparse')

    def test_ambiguous_approach(self):
        for i,d in enumerate(np.linspace(.25,.55,20)):
            self.data[i]=Observation(self.data[i].tire_offset,d)
        self.assertEqual(self.read().status,'unstable')
        self.data[2]=Observation(np.ones(2),np.nan)
        with self.assertRaises(ValueError):
            self.read()

    def test_unordered(self):
        self.times[17]=self.times[16]
        with self.assertRaises(ValueError):
            self.read()

    def test_blind_examples(self):
        for case,status in [('clear','accepted'),('lost_band','sparse'),
                            ('parallel','sparse'),('switched_edge','switch')]:
            _,raw,_,values,result=list(trial(83,case))[1]
            self.assertEqual(result.status,status)
            self.assertEqual(len(raw),20)
            if status=='accepted':
                self.assertLess(max(values),.05)
            else:
                self.assertFalse(values)
