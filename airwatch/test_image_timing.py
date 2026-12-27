import copy
import json
import unittest

import numpy as np

from . import image_timing as model
from . import image_timing_results as report
from . import image_timing_stream as replay
from .test_image_sparse import fixture


class TimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models,cls.band = model.defense.guard.load_models()
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))
        cls.baseline = model.defense.validate(json.loads(model.defense.MODEL.read_text()))

    def test_disjoint(self):
        panels = model.defense.repeat
        role,start,n = panels.SPLITS[panels.TIMING]
        self.assertEqual((role,n%40),('test',0))
        self.assertNotIn('api05',model.TRAIN)
        self.assertNotIn('age20',model.TRAIN)
        for key,(_,i,k) in {**panels.SPLITS,**panels.study.SETS}.items():
            if key!=panels.TIMING:
                self.assertTrue(i+k<=start or start+n<=i)

    def test_invalid_model(self):
        for key in ('beta','sd','net','cuts','models'):
            spec = copy.deepcopy(self.spec)
            if key=='models':
                spec[key][0] = 'wrong'
            elif key=='net':
                spec['weights']['net'][0][0][0] = np.inf
            elif key=='cuts':
                spec['cuts']['network']['strict'] = -100.
            else:
                spec['weights']['age'][key][0] = np.nan
            with self.assertRaises(ValueError):
                model.validate(spec)

    def test_no_absolute_time(self):
        row = np.array([[.9,.2],[2.,1.5]])
        tags = np.array([0.,.8])
        a = dict(speed=np.array([10.,12.]),unit=np.array([[0.,1.,0.],[0.,1.,0.]]),
                 ray=np.ones(2),step_scale=np.ones(2))
        b = dict(motion=(None,None,np.ones(2)))
        def shifted(seconds):
            return model.evidence(a,b,np.ones(2),row+seconds,tags+seconds)
        np.testing.assert_allclose(shifted(0.),shifted(100.),atol=1.e-10)

    def test_unavailable_and_hidden_fields(self):
        ds = fixture()
        tag = model.band.sparse.channel(ds,'loss')
        calls = model.candidates(ds,tag,self.models)
        ds[2][:,6] = 0.
        ds[2][:,5] = 201.
        ds[3][:,8:16] = -20.
        ds[3][5:7,2:5] = 450.
        other = model.candidates(ds,tag,self.models)
        for a,b in zip(calls,other,strict=True):
            for key in ('issued','time','point','x','evidence'):
                np.testing.assert_equal(a[key],b[key])
        absent = model.candidates(ds,np.full_like(tag,np.nan),self.models)
        for a in absent:
            self.assertFalse(a['issued'].any())

    def test_ablation_inputs(self):
        x = np.ones((5,len(model.FEATURES)))
        cut = len(model.defense.FEATURES)
        np.testing.assert_equal(model.design(x,'motion'),x[:,:cut])
        np.testing.assert_equal(model.design(x,'age'),x[:,cut:])
        x[:,cut:] *= 10.
        self.assertEqual(model.design(x,'motion').max(),1.)
        self.assertEqual(model.design(x,'age').min(),10.)

    def test_previous_model_and_nesting(self):
        ds = fixture()
        tags = model.band.sparse.channel(ds,'loss')
        decisions = model.candidates(ds,tags,self.models)
        scored = report.outcomes(decisions,self.spec,self.baseline)
        previous = model.proxy.outcomes(ds,tags,self.models,self.baseline)
        np.testing.assert_equal(scored['previous','strict'],previous['learned'])
        np.testing.assert_equal(scored['previous','wide'],previous['wide'])
        for method in model.METHODS:
            for side in ('forward','backward'):
                strict = scored[method,'strict'][side]
                wide = scored[method,'wide'][side]
                self.assertFalse((strict['issued']&~wide['issued']).any())

    def test_stream_and_ties(self):
        for method in model.METHODS:
            result = replay.verify(fixture(),self.models,self.band,self.spec,'mix05',method,'strict')
            self.assertLess(result['max_score_difference'],1.e-6)
        reader = replay.Reader(self.models,self.band,self.spec)
        reader.report(.2,0.,None,[0.,0.,0.],[10.,0.,0.])
        with self.assertRaises(ValueError):
            reader.frame(.2,.1,[])
        with self.assertRaises(ValueError):
            replay.Reader(self.models,self.band,self.spec,'invalid')

    def test_network_validation(self):
        with self.assertRaises(ValueError):
            model.network(np.ones((3,5)),np.zeros((3,1)))
        with self.assertRaises(ValueError):
            model.network(np.ones((3,5)),np.full((3,2),2.))
