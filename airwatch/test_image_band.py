import copy
import json
import unittest

import numpy as np

from . import image_band as model
from . import image_band_results as report
from . import image_band_stream as replay
from .test_image_sparse import fixture


class BandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = model.load_models()
        cls.band = model.validate(json.loads(model.MODEL.read_text()))

    def test_order_statistic(self):
        self.assertEqual(model.radius(np.arange(20)),18.)
        for x in ([],[1.]*8,[np.nan]*20,[-1.]*20,[np.inf]*20):
            with self.assertRaises(ValueError):
                model.radius(np.array(x))

    def test_separate_seeds(self):
        panels = report.repeat
        role,start,n = panels.SPLITS[panels.BAND]
        self.assertEqual((role,n%40),('test',0))
        for key,(_,i,k) in {**panels.SPLITS,**panels.study.SETS}.items():
            if key!=panels.BAND:
                self.assertTrue(i+k<=start or start+n<=i)

    def test_bad_signature_and_calibration(self):
        for field in ('models','cuts','weights'):
            spec = copy.deepcopy(self.band)
            if field=='models':
                spec[field][0] = 'changed'
            elif field=='cuts':
                spec[field]['jump']['fixed'] = -1.
            else:
                spec[field]['sd'][0] = np.nan
            with self.assertRaises(ValueError):
                model.validate(spec)
        with self.assertRaises(ValueError):
            replay.Reader(self.models,self.band,policy='unsafe')

    def test_larger_radius_on_stress(self):
        ds = fixture()
        tags = model.sparse.channel(ds,'loss')
        for a in model.first(ds,tags,self.models):
            radii = {(k,p):v for k,p,v in model.bands(a['x'],self.band)}
            for key in model.SCALES:
                self.assertTrue((radii[key,'normal']>0.).all())
                self.assertTrue((radii[key,'stress']>=radii[key,'normal']).all())

    def test_independent_of_truth_labels(self):
        ds = fixture()
        tags = model.sparse.channel(ds,'loss')
        a = model.first(ds,tags,self.models)
        ds[2][:,6] = 0.
        ds[3][:,8:16] = -50.
        b = model.first(ds,tags,self.models)
        for original,other in zip(a,b,strict=True):
            for field in ('point','time','issued','x'):
                np.testing.assert_array_equal(original[field],other[field])

    def test_scenarios_do_not_change_source(self):
        ds = fixture()
        original = [x.copy() for x in ds]
        for key in report.CHANNELS:
            perturbed,tag = report.sample(ds,key)
            for x,y in zip(original,ds,strict=True):
                np.testing.assert_equal(x,y)
            if key=='large':
                np.testing.assert_equal(perturbed[3][:,15:],1.5*ds[3][:,15:])
            if key=='yaw':
                np.testing.assert_allclose(np.linalg.norm(perturbed[2][:,2:5],axis=1),1.)
                self.assertFalse(np.array_equal(perturbed[2],ds[2]))

    def test_sequential(self):
        for source in ('loss','large','yaw','reset'):
            stats = replay.verify(fixture(),self.models,self.band,source,'learned','stress')
            self.assertLess(stats['max_radius_error_m'],1.e-6)
            if source=='loss':
                self.assertEqual(stats['issued'],[0,1,1])

    def test_interval_on_first_call_only(self):
        reader = replay.Reader(self.models,self.band)
        for amount in (-70.,0.,70.):
            reader.reset()
            out = replay.base.base.stream.replay(reader,replay.base.base.demo(amount))
            if amount:
                self.assertLess(out['low_m'],amount)
                self.assertGreater(out['high_m'],amount)
                self.assertAlmostEqual((out['low_m']+out['high_m'])/2.,amount)
            else:
                self.assertIsNone(out)
