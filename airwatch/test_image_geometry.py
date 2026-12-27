import copy
import json
import unittest

import numpy as np

from . import image_epoch as epoch
from . import image_epoch_stream as stream
from . import image_geometry as model
from . import image_geometry_trials as repeat
from .image_geometry_stream import Reader,demo


class GeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))

    def test_held_out(self):
        old = dict(epoch.study.SETS)
        with self.assertRaisesRegex(RuntimeError,'stop'):
            with repeat.registered() as split:
                self.assertEqual(epoch.study.SETS[split],repeat.DESIGN)
                with self.assertRaisesRegex(RuntimeError,'already'):
                    with repeat.registered():
                        self.fail()
                role,seed,n = repeat.DESIGN
                for _,i,count in old.values():
                    self.assertTrue(i+count<=seed or seed+n<=i)
                self.assertEqual(role,'test')
                raise RuntimeError('stop')
        self.assertEqual(epoch.study.SETS,old)

    def test_bad_model(self):
        for key,value in [('sd',0.),('beta',np.nan),('mean',np.inf),('coef',np.nan)]:
            bad = copy.deepcopy(self.spec)
            bad['weights'][key][0] = value
            with self.assertRaises(ValueError):
                Reader(bad)
        bad = copy.deepcopy(self.spec)
        bad['cuts']['strict']['protected'] = -1.
        with self.assertRaises(ValueError):
            Reader(bad)
        with self.assertRaises(ValueError):
            Reader(self.spec,'undefined')

    def test_invalid_floor(self):
        for floor in (0.,-1.,1.2,np.nan):
            with self.assertRaises(ValueError):
                epoch.link(None,None,None,None,None,None,None,floor=floor)

    def test_exact_side_and_approach(self):
        for x in (-70.,70.):
            self.assertIsNone(stream.replay(Reader(self.spec,'g15'),demo(x,2.8)))
            for method,policy in [('strict','nominal'),('kinematic','nominal'),('logistic','protected')]:
                first = stream.replay(Reader(self.spec,method,policy),demo(x,2.8))
                self.assertAlmostEqual(first['release_s'],6.6)
                self.assertAlmostEqual(first['displacement_m'],x)
                self.assertAlmostEqual(first['exposure_s'],3.2)
            side = stream.replay(Reader(self.spec,'g15'),demo(x,2.8,offset=1200.))
            self.assertAlmostEqual(side['displacement_m'],x)

    def test_no_false_causality(self):
        for method in model.METHODS:
            self.assertIsNone(stream.replay(Reader(self.spec,method),demo(0.,4.8)))
            self.assertIsNone(stream.replay(Reader(self.spec,method),demo(-95.,2.,offset=0.)))

    def test_missing_measurement(self):
        for method in ('g06','strict','logistic'):
            self.assertIsNone(stream.replay(Reader(self.spec,method),stream.demo(90.,2.,True)))

    def test_reset(self):
        r = Reader(self.spec,'strict')
        stream.replay(r,demo(-70.,2.8))
        r.reset()
        self.assertFalse(r.frames)
        self.assertIsNone(r.first)
        self.assertIsNone(r.previous)
        self.assertIsNone(stream.replay(r,demo(0.,2.8)))

    def test_track_numbers_and_time_origin(self):
        def replay(base,key,method):
            r = Reader(self.spec,method)
            for e in demo(-90.,2.8):
                if 't' in e:
                    e['objects'][0][-1] = key
                for k in ('t','arrival','sample','release','api'):
                    if k in e:
                        e[k] += base
                stream.replay(r,[e])
            return r.first
        for method in ('logistic','robust','strict'):
            a = replay(0.,1,method)
            b = replay(3.,599,method)
            self.assertAlmostEqual(b['release_s']-a['release_s'],3.)
            self.assertAlmostEqual(a['score'],b['score'])
            self.assertAlmostEqual(a['displacement_m'],b['displacement_m'])

    def test_true_labels_not_predictors(self):
        # Only the last slot field differs. All predictions, including scores, must agree.
        frames = np.zeros((2,epoch.study.CAMERA))
        frames[:,0] = [0.,1.]
        frames[:,1] = [.1,1.1]
        frames[:,2:6] = [0.,1.,0.,7.]
        rows = np.zeros((2,19))
        rows[:,0] = [.2,1.2]
        rows[:,1] = [0.,1.]
        rows[:,9] = [0.,1.]
        rows[:,3] = 800.
        rows[:,5] = 40.
        rows[1,2] = 110.
        def run(label):
            frames[:,6] = label
            rows[:,15] = 70.*label
            ds = np.array([2]),np.array([2]),frames,rows
            return next(model.batches(ds,'ms50',self.spec['weights']))
        a,b = run(0.),run(1.)
        self.assertFalse(a[3].any())
        self.assertTrue(b[3].all())
        for name in model.METHODS:
            self.assertTrue(a[2][name][0][-1])
            for x,y in zip(a[2][name],b[2][name],strict=True):
                np.testing.assert_array_equal(x,y)

    def test_no_cross_episode_pair(self):
        rows = np.array([[.1,0.,0.,500.,0.,40.,0.,0.],[1.1,1.,110.,500.,0.,40.,0.,0.]])
        o = np.zeros((2,3,4))
        o[:,0] = [0.,1.,0.,1.]
        a,b = epoch.compare(rows,rows[:,1],rows[:,1],o,np.ones(2,bool),
                            np.arange(2),model.SIGMA,floor=model.FLOOR)
        for eligible,_,_ in model.screens(a,b,self.spec['weights']).values():
            self.assertFalse(eligible.any())

    def test_reference_threshold(self):
        old = json.loads(epoch.MODEL.read_text())
        self.assertEqual(self.spec['cuts']['g15']['nominal'],
                         old['cuts']['ms50']['agreement'][epoch.BUDGETS[0]])

    def test_coincident_scores(self):
        for x in (-80.,80.):
            a,b = [stream.replay(Reader(self.spec,m,'protected'),demo(x,.1))
                   for m in ('logistic','robust')]
            self.assertEqual(a['score'],b['score'])
            self.assertEqual(a['release_s'],b['release_s'])
            self.assertNotEqual(a['displacement_m'],b['displacement_m'])
