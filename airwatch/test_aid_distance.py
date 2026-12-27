import json
import unittest

import numpy as np

from . import aid_distance as m
from .test_anchor import empty
from .test_rebound import track


class DistanceTests(unittest.TestCase):
    def test_huber_robustness(self):
        x = np.zeros((51,2))
        y = np.full(51,4.)
        y[0] = 500.
        self.assertAlmostEqual(m.huber(x,y)['coef'][0],4.1,places=5)
        with self.assertRaises(ValueError):
            m.huber(x[:-1],y)

    def test_first_decision_identical_and_credit_requires_whole_history(self):
        ns = np.array([0,2,2,1,0,1])
        truth = dict(current=np.array([25.,25.,-22.,0.,0.,-25.]),verified=np.ones(6,bool))
        d = np.array([15.,19.,-15.,-12.,12.,-14.])
        a = np.array([35.,25.,-22.,-20.,20.,-25.])
        ok,bank = m.errors(d,ns,truth,dict(original=a,alt=d))
        np.testing.assert_equal(ok,[[True,False],[False,False]])
        self.assertEqual(bank['original'][0][0,0],10.)
        self.assertEqual(bank['alt'][0][0,0],10.)

    def test_prediction_never_crosses_signed_lower_limit(self):
        model = m.validate(json.loads(m.MODEL.read_text()))
        q = m.aid.extract(track(30.,0.),empty(12),np.array([12]),False)
        h = np.linspace(-90.,90.,12)
        q['verified'] = h,np.ones_like(h),np.ones(12,bool)
        for mode in m.aid.MODES:
            bank = m.predict(q,h*.95,model['weights'][mode])
            for v in bank.values():
                self.assertTrue(np.all(np.sign(h)*v>=.95*abs(h)))
        with self.assertRaises(ValueError):
            m.predict(q,-h,model['weights']['raw'])
        model['weights']['raw']['motion']['coef'][0] = np.nan
        with self.assertRaises(ValueError):
            m.validate(model)
