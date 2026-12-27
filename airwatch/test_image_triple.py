import copy
import json
import unittest

import numpy as np

from . import image_triple as model
from . import image_triple_results as results
from .image_triple_stream import Reader,demo,stream


def dataset():
    frames = np.zeros((8,model.epoch.study.CAMERA))
    frames[:,0] = np.tile(np.arange(4.),2)
    frames[:,1] = frames[:,0]+.1
    frames[:,2:7] = [0.,1.,0.,1.,1.]
    rows = np.zeros((8,19))
    rows[:,0] = frames[:,0]+.3
    rows[:,1] = frames[:,0]
    rows[:,2] = [0.,40.,80.,120.,0.,40.,80.,120.]
    rows[:,3] = 500.
    rows[:,5] = 40.
    return np.array([4,4]),np.array([4,4]),frames,rows


class TripleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))

    def test_boundary(self):
        _,ok,x,_,_ = next(model.arms(dataset()))
        self.assertEqual(ok.tolist(),[False,False,True,True]*2)
        np.testing.assert_array_equal(x[2:4],x[6:8])

    def test_does_not_use_sample(self):
        events = list(demo(100.,.3,500.))
        first = stream.replay(Reader(self.spec),events)
        self.assertIsNotNone(first)
        for e in events:
            if 'release' in e:
                e['sample'] = e['api']-1000.
        self.assertEqual(first,stream.replay(Reader(self.spec),events))

    def test_no_label_or_age_shortcut(self):
        ds = dataset()
        old = list(model.arms(ds))
        ds[3][:,8:16] = 12345.
        ds[2][:,6] = 0.
        for a,b in zip(old,model.arms(ds),strict=True):
            np.testing.assert_array_equal(a[1],b[1])
            np.testing.assert_array_equal(a[2],b[2])
            self.assertFalse(b[3].any())

    def test_ineligible_after_link_change(self):
        ds = dataset()
        ds[2][2,5] = 2.
        _,ok,_,_,_ = next(model.arms(ds))
        self.assertFalse(ok[:4].any())

    def test_inputs_removed(self):
        x = np.ones((1,32))
        w = self.spec['weights']
        self.assertFalse(model.normalize(x,w['motion'])[:,:12].any())
        for sl in (slice(8,12),slice(22,None)):
            self.assertFalse(model.normalize(x,w['current'])[:,sl].any())

    def test_no_future_reports(self):
        ds = dataset()
        early = next(model.arms(ds))[2][2]
        ds[3][3:,2] = 300.
        np.testing.assert_array_equal(early,next(model.arms(ds))[2][2])

    def test_cut(self):
        ok = np.array([False,True,True,True])
        score = np.array([[2.,2.],[1.,5.],[3.,3.]])
        _,z,p = model.select(ok,score,np.full_like(score,20.),[2.,2.])
        self.assertEqual(z.tolist(),[0.,0.,-3.,1.])
        self.assertEqual(p[-2:].tolist(),[-20.,20.])

    def test_shifted_age_profiles(self):
        ds = dataset()
        ds[3][:,:2] += 4.
        ds[3][:,5] = np.arange(8)+45.
        ds[3][:,15] = np.arange(8)
        pair = results.challenge(ds,'stale_pair')[3]
        pos = results.challenge(ds,'stale_position')[3]
        self.assertEqual(pos[:,2].tolist(),[0.,0.,40.,80.]*2)
        self.assertEqual(pair[:,5].tolist(),[45.,45.,46.,47.,49.,49.,50.,51.])
        np.testing.assert_array_equal(pos[:,5],ds[3][:,5])
        np.testing.assert_array_equal(pair[:,:2],ds[3][:,:2])
        self.assertEqual(pos[:,15].tolist(),[0.,0.,1.,2.,4.,4.,5.,6.])
        trimmed = results.challenge(ds,'dedup_position')
        self.assertEqual(trimmed[1].tolist(),[3,3])
        self.assertEqual(len(trimmed[3]),6)

    def test_reset(self):
        r = Reader(self.spec)
        self.assertIsNotNone(stream.replay(r,demo(100.,.3,500.)))
        r.reset()
        self.assertIsNone(r.penultimate)
        self.assertIsNone(stream.replay(r,demo(0.,.3,500.)))

    def test_invalid_weights(self):
        w = copy.deepcopy(self.spec)
        w['weights']['history']['params'][3][1] = float('nan')
        with self.assertRaises(ValueError):
            model.validate(w)
        with self.assertRaises(ValueError):
            Reader(self.spec,'unknown')
