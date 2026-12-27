import json
import unittest

import numpy as np

from . import cancel_velocity as model
from .cancel_velocity_results import measure


def fixture(n):
    rows = np.zeros((n,14))
    rows[:,0] = rows[:,10] = rows[:,13] = 1.
    rows[:,2] = rows[:,9] = np.arange(n)
    rows[:,3] = 40.*np.arange(n)
    rows[:,6] = 40.
    return rows


class VelocityTests(unittest.TestCase):
    def test_no_future_or_clock_leakage(self):
        a = fixture(7)
        b = a.copy()
        b[5:,3:6] += 1000.
        b[:,[2,9]] += 7200.
        end,x = model.windows(a[:5],np.array([5]))
        other,y = model.windows(b,np.array([7]))
        self.assertEqual(end.tolist(),[4])
        self.assertEqual(other.tolist(),[4,5,6])
        spec = model.validate(json.loads(model.MODEL.read_text()))
        for key,z in model.predict(x,spec['weights']):
            np.testing.assert_allclose(z,dict(model.predict(y,spec['weights']))[key][:1])
        self.assertEqual(x['kink'][0],0.)

    def test_no_crossing_boundary(self):
        a = fixture(10)
        a[7,1] = 1.
        end,_ = model.windows(a,np.array([5,5]))
        self.assertEqual(end.tolist(),[4])
        a[0,0] = 0.
        self.assertEqual(len(model.windows(a,np.array([5,5]))[0]),0)
        with self.assertRaises(ValueError):
            model.windows(a,np.array([9]))

    def test_first_hit_cannot_be_replaced(self):
        ns = np.ones(9,int)
        ns[4] = 2
        y = np.zeros(10)
        y[5] = 50.
        truth = dict(current=y,lag=0.*y,verified=np.ones(10,bool))
        def run(pos):
            return measure(ns,truth,np.array(pos),np.ones(len(pos)),.5)
        self.assertTrue(run([5])['by6'][0])
        self.assertFalse(run([0,5])['supported'][0])
        self.assertFalse(run([5,7])['supported'][0])
        self.assertTrue(run([4,5])['early'][0])
        self.assertFalse(run([4,5])['valid'][0])
        self.assertEqual(run([3,5])['rank9'][0],.5)
        with self.assertRaises(ValueError):
            run([5,4])

    def test_calibration_uses_worst_control_not_shifted_arms(self):
        ns = np.ones(900,int)
        z = np.full(900,1.e6)
        z[::3] = 0.
        z[6::9] = np.arange(100)
        self.assertEqual(model.calibration(z,np.arange(900),ns),[98.,90.])
        spec = json.loads(model.MODEL.read_text())
        spec['weights']['motion']['sd'][0] = 0.
        with self.assertRaises(ValueError):
            model.validate(spec)
