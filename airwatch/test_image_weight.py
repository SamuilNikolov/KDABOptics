import copy
import json
import unittest

import numpy as np

from . import image_weight as model
from . import image_weight_results as report
from . import image_weight_stream as replay
from .test_image_sparse import fixture


class WeightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))
        cls.detector = model.geometry.validate(json.loads(model.geometry.MODEL.read_text()))

    def test_fresh_timing(self):
        panels = report.repeat
        role,start,n = panels.SPLITS[panels.WEIGHT]
        self.assertEqual((role,n%40),('test',0))
        for key,(_,i,k) in {**panels.SPLITS,**panels.study.SETS}.items():
            if key!=panels.WEIGHT:
                self.assertTrue(i+k<=start or start+n<=i)
        self.assertNotEqual(model.FIT_SALT,model.TEST_SALT)

    def test_model_validation(self):
        for key,value in [('robust',np.nan),('mean',np.inf),('sd',0.),('tolerance',-np.inf)]:
            spec = copy.deepcopy(self.spec)
            spec['weights'][key][0] = value
            with self.assertRaises(ValueError):
                model.validate(spec)
        with self.assertRaises(ValueError):
            replay.Reader(self.detector,self.spec,estimate='none')
        with self.assertRaises(ValueError):
            model.fit(np.empty((0,len(model.FEATURES))),[],[],[])

    def test_learns_sensor_preference(self):
        x = np.zeros((24,len(model.FEATURES)))
        step = np.full(24,20.)
        ray = np.full(24,70.)
        for target,sign in [(step,-1.),(ray,1.)]:
            fitted = model.fit(x,step,ray,target)
            for kind in ('robust','tolerance'):
                self.assertGreater(sign*fitted[kind][0],2.)

    def test_bounded_on_usable_pairs(self):
        ds = fixture()
        ds[3][7,5] += 4.
        ds[3][7,3] += 1.6
        tag = model.sparse.channel(ds,'loss')
        active = 0
        for _,_,a,b,_,_ in model.sparse.comparisons(ds,tag,'bridge'):
            valid,_,step,ray = model.evidence(a,b)
            active += valid.sum()
            values = model.estimates(a,b,self.spec['weights'])
            self.assertEqual(tuple(values),model.ESTIMATES)
            for v in values.values():
                self.assertTrue((v[valid]>=np.minimum(ray,step)[valid]-1.e-9).all())
                self.assertTrue((v[valid]<=np.maximum(ray,step)[valid]+1.e-9).all())
        self.assertGreaterEqual(active,2)

    def test_earlier_result_and_same_calls(self):
        ds = fixture()
        tag = model.sparse.channel(ds,'loss')
        ref = model.sparse.decisions(ds,tag,'bridge',self.detector)
        decisions = report.decisions(ds,tag,self.spec,self.detector)
        for (method,name),arms in decisions.items():
            for a,b in zip(arms,ref[method],strict=True):
                for field in a:
                    if field!='point' or name=='original':
                        np.testing.assert_equal(a[field],b[field])

    def test_no_uses_of_hidden_fields(self):
        ds = fixture()
        tag = model.sparse.channel(ds,'loss')
        first = report.decisions(ds,tag,self.spec,self.detector)
        ds[2][:,6] = 0.
        ds[2][:,5] = 201.
        ds[3][:,8:16] = -30.
        other = report.decisions(ds,tag,self.spec,self.detector)
        for k,v in first.items():
            for a,b in zip(v,other[k],strict=True):
                for field in ('issued','eligible','time','point'):
                    np.testing.assert_equal(a[field],b[field])

    def test_sequential_reader(self):
        for method in model.sparse.METHODS:
            for name in ('robust','tolerance','original'):
                x = replay.verify(fixture(),self.spec,self.detector,'loss',method,name)
                self.assertEqual(x['issued'],[0,1,1])
                self.assertLess(x['max_error_m'],1.e-6)

    def test_no_tag_abstains(self):
        ds = fixture()
        tag = model.sparse.channel(ds,'absent')
        for v in report.decisions(ds,tag,self.spec,self.detector).values():
            for arm in v:
                self.assertFalse(arm['issued'].any())
