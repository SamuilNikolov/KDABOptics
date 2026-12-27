import copy
import json
import unittest

import numpy as np

from . import image_broad as model
from . import image_jump_results as report
from . import image_jump_stream as replay
from .test_image_sparse import fixture


class BroadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = model.base.band.load_models()
        cls.old = model.source_model()
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))

    def test_separation(self):
        p = report.repeat
        role,start,n = p.SPLITS[p.BROAD]
        self.assertEqual((role,start,n),('test',model.SALT,120))
        for k,(_,i,size) in {**p.SPLITS,**p.study.SETS}.items():
            if k!=p.BROAD:
                self.assertTrue(i+size<=start or start+n<=i)
        self.assertEqual(model.PROTECT,model.prior.CHANNELS)
        self.assertFalse({'outside','return'}&set(model.PROTECT))

    def test_matched_faults(self):
        ds = fixture()
        seen = []
        for salt in range(model.SALT,model.SALT+48):
            _,base,reject,_ = model.fixture(ds,'mix05',salt)
            _,large,flags,_ = model.fixture(ds,'large',salt)
            _,outside,other,_ = model.fixture(ds,'outside',salt)
            _,brief,mask,_ = model.fixture(ds,'return',salt)
            np.testing.assert_equal(reject,flags)
            np.testing.assert_equal(reject,other)
            np.testing.assert_equal(reject,mask)
            finite = np.isfinite(base)
            delta = large[finite]-base[finite]
            excess = outside[finite]-base[finite]
            np.testing.assert_allclose(excess,delta+.75*np.sign(delta),atol=1.e-9)
            t = ds[3][finite,0]
            u = np.random.default_rng(salt+371001).uniform(2.,12.)
            np.testing.assert_allclose(brief[finite]-base[finite],delta*(t<u+3.),atol=1.e-9)
            seen.extend(abs(excess[excess!=0.]))
        self.assertGreater(len(seen),10)
        self.assertTrue(1.6999<=min(seen)<=max(seen)<=2.4001)

    def test_original_does_not_change(self):
        ds = fixture()
        tags = model.base.sparse.channel(ds,'loss')
        old = model.prior.decisions(ds,tags,self.old,self.models,model.prior.source_model())
        new = model.decisions(ds,tags,self.spec,self.models,self.old)
        np.testing.assert_equal(old['direction'],new['source'])

    def test_validation(self):
        for field in ('count','net','radius','cut','source'):
            spec = copy.deepcopy(self.spec)
            if field=='net':
                spec['weights']['net'][1][1] = np.nan
            elif field in ('radius','source'):
                spec[field] = 0.
            else:
                spec['cuts']['direction'][field] = 9 if field=='count' else np.nan
            with self.assertRaises(ValueError):
                model.validate(spec)

    def test_no_future_scores(self):
        ds = fixture()
        tags = model.base.sparse.channel(ds,'loss')
        def run():
            _,t,a,b,x,_,_ = list(model.base.batches(ds,tags))[1]
            result = model.screens(a,b,x,self.models,self.old,self.spec['weights'])
            return {key:score[t<8.] for key,(_,score,_) in result.items()}
        first = run()
        self.assertTrue((first['direction']!=0.).any())
        ds[3][8:,2] += 60.
        ds[2][:,6] = 0.
        ds[2][:,5] = 13.
        ds[3][:,8:16] = 0.
        after = run()
        for k in model.METHODS:
            np.testing.assert_allclose(first[k],after[k],rtol=1.e-12,atol=1.e-12)

    def test_reader(self):
        for method in model.METHODS:
            v = replay.verify(fixture(),self.models,self.old,self.spec,'return',method,model)
            self.assertLess(v['max_error_m'],1.e-6)

    def test_control_union(self):
        identical = np.arange(100)<8
        values = {c:identical.copy() for c in model.CHANNELS}
        values['outside'][10] = True
        result = report.union_table({'recalibrated':values},self.spec,model)
        self.assertEqual([row['false'] for row in result],[8,9])
