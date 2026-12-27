import copy
import json
import unittest

import numpy as np

from . import image_context as model
from .image_context_stream import Reader,cached,stream


class ContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))

    def test_three_overlapping_triples(self):
        ok = np.array([False,False,True,True,True,False,True,True,True])
        x = np.arange(len(ok)*32).reshape(-1,32)
        valid,z = model.window(ok,x)
        self.assertEqual(np.flatnonzero(valid).tolist(),[4,8])
        np.testing.assert_array_equal(z[4,:32],x[4])
        np.testing.assert_array_equal(z[4,32:],x[2,4:])
        self.assertTrue(np.all(model.masked(z)[:,32:]==0.))
        np.testing.assert_array_equal(model.masked(z)[:,:32],x)

    def test_later_rows_do_not_change_features(self):
        x = np.random.default_rng(83).normal(size=(15,32))
        ok = np.arange(15)>=2
        full = model.window(ok,x)
        prefix = model.window(ok[:8],x[:8])
        for a,b in zip(full,prefix,strict=True):
            np.testing.assert_array_equal(a[:8],b)

    def test_hardest_neutral_only(self):
        z = np.array([[.3],[.8],[.9],[-.5],[.3],[.8]])
        groups = np.array([1,1,-1,0,0,1])
        p = [np.ones((1,1)),np.zeros(1),np.array([[0.,1.,-1.]]),np.zeros(3)]
        self.assertEqual(model.base.hardest(z,p,groups).tolist(),[3,1])
        with self.assertRaises(ValueError):
            model.base.hardest(z,p,np.full(6,-1))

    def test_mining_does_not_accept_displaced_rows(self):
        sample = np.ones((5,32)),np.ones(5),np.zeros(5)
        with self.assertRaises(ValueError):
            model.base.fit(sample,'history',controls=np.arange(5))

    def test_matched_training(self):
        w = self.spec['weights']
        for key in model.NETWORKS:
            self.assertEqual(w[key]['counts'],w['five']['counts'])
        self.assertEqual(w['short']['mean'][32:],[0.]*28)
        self.assertTrue(np.any(np.array(w['five']['sd'][32:])>.05))

    def test_frozen_network(self):
        old = json.loads(model.cache.MODEL.read_text())
        self.assertEqual(old['weights']['broad'],self.spec['weights']['frozen'])

    def test_no_epoch_or_absolute_time(self):
        a = stream.replay(Reader(self.spec),cached.demo(100.,.3,500.,0))
        self.assertIsNotNone(a)
        events = list(cached.demo(100.,.3,500.,0))
        for event in events:
            for key in ('release','api','arrival','t'):
                if key in event:
                    event[key] += 2.
            if 'api' in event:
                event['sample'] = event['api']-1.8
        b = stream.replay(Reader(self.spec),events)
        self.assertAlmostEqual(b['release_s'],a['release_s']+2.)
        self.assertAlmostEqual(b['displacement_m'],a['displacement_m'])

    def test_no_late_insertion(self):
        r = Reader(self.spec)
        stream.replay(r,cached.demo(100.,.3,500.,0))
        self.assertEqual(len(r.recent),5)
        self.assertIsNotNone(r.first)
        r.reset()
        self.assertFalse(r.recent)
        self.assertIsNone(r.first)
        self.assertIsNone(stream.replay(r,cached.demo(0.,.3,500.,0)))

    def test_invalid_model(self):
        w = copy.deepcopy(self.spec)
        w['weights']['age']['mean'] = [0.]*32
        with self.assertRaises(ValueError):
            Reader(w)
        with self.assertRaises(ValueError):
            Reader(self.spec,'unknown')
