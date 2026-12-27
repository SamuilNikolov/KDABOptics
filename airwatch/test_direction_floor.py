import unittest

import numpy as np

from .direction_floor import RULES,excess,lower,limits
from .direction_floor_results import peak,evaluate
from .forward_report import COLUMNS,OBSERVABLE
from .forward_run import SHAPE
from .speed_gate import load


class FloorTests(unittest.TestCase):
    def test_wrong_sign_and_overstatement(self):
        d = np.array([15.,-10.,8.,7.,21.])
        labels = np.array([10.,10.,-2.,0.,10.])
        active = np.array([1,1,1,1,0],bool)
        y = excess(d,2.,3.,labels,active)
        np.testing.assert_allclose(y,[1.,8./3.,2.,5./3.,-np.inf])
        np.testing.assert_allclose(lower(d,2.,3.,1.),[10.,-5.,3.,2.,16.])
        with self.assertRaises(ValueError):
            lower(d,2.,3.,-1.)

    def test_peak_keeps_each_seed_and_view(self):
        x = np.zeros((4,2,3,3,2))
        x[1,1,2,0,1] = 7.
        m = peak(x)
        self.assertEqual(m.shape,(4,2))
        self.assertEqual(m[1,1],7.)
        self.assertEqual(m.sum(),7.)

    def test_forbid_metadata(self):
        x = dict.fromkeys(OBSERVABLE,np.array([1.]))
        cuts = dict.fromkeys(RULES,1.)
        with self.assertRaises(ValueError):
            limits(dict(x,link=1.),cuts)
        self.assertEqual(set(limits(x,cuts)),set(RULES))

    def test_early_responses_and_control(self):
        a = np.zeros((1,*SHAPE))
        for k,v in [('active',1.),('link',1.),('sigma',1.),('speed',20.)]:
            a[...,COLUMNS.index(k)] = v
        a[...,1,:,COLUMNS.index('raw')] = 15.
        a[:,0,0,0,:,COLUMNS.index('raw')] = 12.
        a[:,1,0,1,:,COLUMNS.index('early')] = 1.
        size = np.full((1,1,1,1,1),20.)
        spec = {.05:dict.fromkeys(RULES,0.)}
        rows = dict(evaluate(a,size,load(),spec))
        self.assertEqual(rows[.05,'sigma','joint','all','all']['over'],2)
        r = rows[.05,'sigma','stable',0.,10.]
        self.assertEqual(r['supported'],SHAPE[0]-2)
        self.assertEqual(r['false'],1)
        self.assertEqual(r['over'],1)
        self.assertEqual(rows[.05,'sigma','stable',0.,25.]['possible'],0)
