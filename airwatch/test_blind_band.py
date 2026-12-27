import copy
import json
import unittest

import numpy as np

from . import blind_band as m
from . import blind_band_results as results
from .rebound import FEATURES,POLICIES,prefixes
from .test_rebound import track


def unpack(x):
    a = np.zeros((len(x),len(POLICIES),len(FEATURES)))
    for i,v in prefixes(x):
        a[i] = v.astype('<f4')
    return m.inputs(x,a,np.array([len(x)]))


class BandTests(unittest.TestCase):
    def test_both_signs_and_uncertain_identity(self):
        a = np.array([-40.,6.,26.])
        part = a-2.,a,a+2.,np.ones(3)
        lo,mid,hi,d = m.band(part,4.,np.ones(3,bool))
        np.testing.assert_equal(d,[-34.,0.,20.])
        self.assertTrue((lo<=mid).all() and (hi>=mid).all())
        left,right = m.targets(dict(current=a,verified=np.array([False,True,False])))
        np.testing.assert_equal(left,[-40.,6.,0.])
        np.testing.assert_equal(right,[0.,6.,26.])
        with self.assertRaises(ValueError):
            m.band(part,-1.,np.ones(3,bool))

    def test_disjoint_age_windows(self):
        v = m.transfer.extra_age(np.array([1.,2.]),np.array([1.,1.6]))
        self.assertTrue(.1<v['short']<.55<v['nominal']<1.2<v['long']<1.8)
        self.assertEqual(len(set(m.transfer.CASES)),9)
        with self.assertRaises(ValueError):
            m.transfer.extra_age(np.array([1.]),np.array([0.]))

    def test_no_leakage_from_suffix_or_absolute_epoch(self):
        x = track(60.,.2)
        a = unpack(x[:8])
        x[8:,3] = -700.
        x[:,[2,9]] += 30.
        b = unpack(x)
        np.testing.assert_allclose(a['features'],b['features'][:8],atol=1.e-6)
        self.assertEqual(a['features'].shape,(8,m.WIDTH))
        weights = m.validate(json.loads(m.MODEL.read_text()))['weights']
        pred = dict(m.candidates(a,weights))
        complete = dict(m.candidates(b,weights))
        self.assertEqual(tuple(pred),m.METHODS)
        for k in pred:
            for v,w in zip(pred[k],complete[k],strict=True):
                np.testing.assert_allclose(v,w[:8],atol=1.e-6)

    def test_quantiles_and_frozen_shape(self):
        current = m.validate(json.loads(m.MODEL.read_text()))
        altered = copy.deepcopy(current)
        altered['weights']['net']['params'][0].pop()
        with self.assertRaises(ValueError):
            m.validate(altered)
        rng = np.random.default_rng(52)
        x = rng.normal(size=(100,m.WIDTH))
        a = m.fit_net(x,x[:,0])
        b = m.fit_net(x,x[:,0])
        self.assertEqual(a,b)
        self.assertTrue((np.diff(m.quantiles(x,a),axis=1)>=0.).all())

    def test_mask_membership(self):
        v = np.repeat([15.,35.,110.],9)
        a = dict(results.masks('transfer',v))
        np.testing.assert_equal(a['small'].astype(int)+a['middle']+a['large'],np.ones(27))
        np.testing.assert_equal(a['short'].astype(int)+a['nominal']+a['long'],np.ones(27))
