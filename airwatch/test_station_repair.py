import unittest

import numpy as np

from .station_gap import measure
from .station_repair import Repair,calibration
from .station_repair_trials import correct,design


class RepairTests(unittest.TestCase):
    def setUp(self):
        t = np.arange(160)*.05
        t[80:] += .5
        self.events = np.column_stack((t+.01,t))

    def test_closed_only(self):
        a = Repair(calibration()[12],'repair')
        self.assertEqual(a.update(4.,4.4,self.events,[]),0.)
        dt = a.update(5.,5.5,self.events,[])
        self.assertAlmostEqual(dt,measure(self.events,5.5).duration)
        self.assertGreater(dt,.4)
        self.assertEqual(dt,a.update(6.,6.4,self.events,[]))
        with self.assertRaises(ValueError):
            a.update(6.,6.4,self.events,[])

    def test_delivery_precedes_veto(self):
        a = Repair(6.,'supported')
        signals = [(6.,4.25)]
        self.assertGreater(a.update(5.,5.5,self.events,signals),.4)
        self.assertEqual(a.update(6.,6.4,self.events,signals),0.)
        b = Repair(6.,'raw_gap')
        self.assertAlmostEqual(b.update(5.,5.5,self.events,signals),.55)
        c = Repair(6.,'repair')
        self.assertEqual(c.update(3.9,5.5,self.events,signals),0.)

    def test_prefix_and_spatial_projection(self):
        points = np.zeros((2,3))
        data = dict(point=points,velocity=np.array([[50.,0.,0.],[50.,0.,0.]]))
        selected = {0:(3.,3.3),1:(5.,5.5)}
        result = correct(data,selected,{0:0,1:1},[],self.events,6.,'repair')
        prefix = self.events[self.events[:,0]<=5.5]
        second = correct(data,selected,{0:0,1:1},[],prefix,6.,'repair')
        np.testing.assert_array_equal(result['point'],second['point'])
        np.testing.assert_array_equal(result['point'][0],np.zeros(3))
        self.assertGreater(result['point'][1,0],20.)
        self.assertFalse(points.any())
        with self.assertRaises(ValueError):
            correct(data,selected,{0:0,1:0},[],prefix,6.,'repair')

    def test_balanced_design(self):
        self.assertEqual(len(set(design(i) for i in range(815004,815016))),12)
        with self.assertRaises(ValueError):
            design(815003)
