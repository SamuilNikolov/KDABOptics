import json
import unittest

import numpy as np

from . import first_calibration as model
from . import first_calibration_results as scoring
from .test_blind_band import unpack
from .test_rebound import track


class FirstCalibrationTests(unittest.TestCase):
    def test_input_restricted_to_linked_prefix(self):
        rows = track(90.,0.)
        z = unpack(rows)
        d = np.full(len(rows),20.)
        params = model.validate(json.loads(model.MODEL.read_text()))
        net = json.loads(model.old.band.MODEL.read_text())['weights']['net']
        a = model.observations(z,np.array([7]),d,net)
        rows[8:,3] -= 105.
        b = model.observations(unpack(rows),np.array([7]),d,net)
        for key in model.METHODS:
            original = model.intervals(a,key,params)
            revised = model.intervals(dict(b,case=np.array([2]),actual=np.array([-1.])),key,params)
            np.testing.assert_allclose(original,revised)
            self.assertLessEqual(original[0][0],original[1][0])
            self.assertLessEqual(original[1][0],original[2][0])

    def test_optical_strata(self):
        data = dict(ray=np.array([-80.,-5.,10.,70.]),speed=np.full(4,40.),
                    noise=np.full(4,1.),floor=np.array([-40.,-40.,40.,40.]),
                    prediction=np.zeros((4,3)))
        cells = model.parts(data,'optical',None)[-1]
        np.testing.assert_equal(cells,[0,2,3,1])
        with self.assertRaises(ValueError):
            model.parts(data,'truth',None)

    def test_direction_is_distinct_from_coverage(self):
        obs = dict(actual=np.array([23.,-40.,0.,15.]),verified=np.array([True,True,True,False]),
                   low=np.array([23.,-40.,0.,0.]),high=np.array([23.,-40.,0.,15.]))
        mid = np.array([40.,-40.,-30.,15.])
        result = scoring.outcomes(obs,(mid-2.,mid,mid+2.))
        np.testing.assert_equal(result['correct'],[True,True,False,False])
        np.testing.assert_equal(result['covered'],[False,True,False,False])
        np.testing.assert_equal(result['wrong'],[False,False,True,True])
        np.testing.assert_equal(result['false_quiet'],[False,False,True,False])

    def test_disjoint_splits_and_small_size(self):
        scene = model.small.clips('test')[0]
        size,offset,_ = model.small.design('test',855000,scene)
        self.assertTrue(10.<=size<65. and -3.<=offset<3.)
        with self.assertRaises(ValueError):
            model.small.design('dev',855000,scene)
        t = np.array([0.,1.])
        self.assertAlmostEqual(model.small.extra_age(t,t-.1),.1)
        self.assertAlmostEqual(model.small.extra_age(t,t-.75),1.8)

    def test_no_profile_at_inference(self):
        spec = json.loads(model.MODEL.read_text())
        self.assertGreaterEqual(spec['cuts']['first_worst'][0],spec['cuts']['first'][0])
        self.assertGreaterEqual(spec['cuts']['worst'][0],spec['cuts']['pooled'][0])
        spec['cuts']['first'] = [float('nan')]
        with self.assertRaises(ValueError):
            model.validate(spec)
