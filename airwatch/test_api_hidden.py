import json
import unittest

import numpy as np

from . import api_hidden as model
from . import api_hidden_trials as study
from . import api_transport as transport
from .test_relative_clock import track


class SnapshotTests(unittest.TestCase):
    def test_original_payloads_and_reordered_copies(self):
        events = [(1.1,1.,.9,'a',0),(2.3,2.,1.8,'b',1),(2.5,1.,.9,'a',0),
                  (3.2,3.,2.9,'b',2),(5.,4.9,1.8,'c',3),(6.,5.9,5.7,'d',4)]
        self.assertEqual(list(study.accept(events)),[(0,.9,1.1),(1,1.8,2.3),(4,5.7,6.)])

    def test_delivery_information_separated_from_cache_age(self):
        scene = [None]*13
        scene[6] = {1:[0,1,2,3]}
        scene[7] = np.arange(4.)+1.25
        scene[9:13] = [np.zeros(4),np.ones(4),np.ones(4),np.ones(4)]
        src = dict(pulse=np.arange(10.)*.5,point=np.eye(10,3)+np.arange(10.)[:,None],
                   velocity=np.ones((10,3)))
        def variant(k):
            return study.snapshots(scene,src,2.,.7,k)
        a,b,c = map(variant,('queue','disclosed','snapshot'))
        self.assertEqual(a[1],b[1])
        self.assertEqual(b[1],c[1])
        self.assertEqual(a[0].keys(),b[0].keys())
        self.assertGreater(a[0][2][0],b[0][2][0])
        self.assertEqual(c[0][2][0],scene[7][2])

    def test_dynamic_alignment(self):
        for shift in (-130.,0.,45.,95.):
            rows,_ = track(shift=shift)
            q = transport.features(rows,np.array([8]))
            np.testing.assert_allclose(q['level'][3:],shift-45.,atol=1.e-8)
            self.assertEqual(q['x'].shape,(8,72))
            self.assertLessEqual(abs(q['endpoint'][-1]),abs(shift)+1.e-9)
        with self.assertRaises(ValueError):
            transport.endpoint(np.ones(1),np.ones(1),-1.)

    def test_prefixes_independent_of_future_and_origin(self):
        rows,_ = track(shift=73.)
        extra = rows.copy()
        extra[:,[2,9]] += 200.
        extra[6:,3] = -5000.
        complete = transport.features(np.vstack((rows,extra)),np.array([8,8]))
        prefix = transport.features(rows[:6],np.array([6]))
        for k,v in prefix.items():
            np.testing.assert_allclose(v,complete[k][8:14],atol=1.e-6)
        rows[5,1] = 1.
        self.assertEqual(transport.features(rows,np.array([8]))['count'][5],0)

    def test_clock_cancellation_is_not_identifiable(self):
        clean,_ = track(shift=0.,delay=0.)
        hidden,_ = track(shift=45.,delay=.9)
        spec = model.validate(json.loads(model.MODEL.read_text()))
        def screens(rows):
            return list(model.streams(rows,np.array([8]),spec))
        for a,b in zip(screens(clean),screens(hidden),strict=True):
            self.assertEqual(a[:2],b[:2])
            np.testing.assert_equal(a[2],b[2])
            np.testing.assert_allclose(a[-1],b[-1],atol=1.e-5)
        spec['weights']['net']['sd'][0] = 0.
        with self.assertRaises(ValueError):
            model.validate(spec)
