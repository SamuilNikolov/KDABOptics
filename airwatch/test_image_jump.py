import copy
import json
import unittest

import numpy as np

from . import image_jump as model
from . import image_jump_results as report
from . import image_jump_stream as replay
from .test_image_sparse import fixture


class JumpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = model.base.band.load_models()
        cls.old = model.source_model()
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))

    def test_panel_separation(self):
        p = report.repeat
        role,start,n = p.SPLITS[p.JUMP]
        self.assertEqual((role,start,n),('test',model.SALT,120))
        for k,(_,i,size) in {**p.SPLITS,**p.study.SETS}.items():
            if k!=p.JUMP:
                self.assertTrue(i+size<=start or start+n<=i)

    def test_steps_do_not_follow_shift_onset(self):
        ds = fixture()
        for channel in ('independent','mixed','large','ramp','rough'):
            before = model.fixture(ds,channel,model.SALT)
            other = tuple(x.copy() for x in ds)
            other[3][:,13:] = -123.
            after = model.fixture(other,channel,model.SALT)
            np.testing.assert_equal(before,after)

    def test_matched_clock_and_rejection(self):
        ds = fixture()
        observed = []
        for i in range(32):
            seed = model.SALT+i
            _,nominal,flags,_ = model.fixture(ds,'mix05',seed)
            _,step,mask,_ = model.fixture(ds,'mixed',seed)
            _,bigger,bigmask,_ = model.fixture(ds,'large',seed)
            _,weak,miss,_ = model.fixture(ds,'degraded',seed)
            np.testing.assert_equal(step,weak)
            np.testing.assert_equal(mask,flags)
            np.testing.assert_equal(mask,bigmask)
            self.assertFalse((miss&~mask).any())
            finite = np.isfinite(nominal)
            delta = abs(step[finite]-nominal[finite])
            if (delta>0.).any():
                shift = delta[delta>0.]
                observed.append(shift[0])
                self.assertTrue(np.all((shift>.19999)&(shift<.90001)))
                np.testing.assert_allclose(shift,shift[0],atol=1.e-9)
                large = abs(bigger[finite]-nominal[finite])[delta>0.]
                np.testing.assert_allclose(large,shift+.75)
        self.assertGreater(len(set(observed)),5)

    def test_baseline_replay(self):
        ds = fixture()
        tags = model.base.sparse.channel(ds,'loss')
        original = model.base.decisions(ds,tags,self.old,self.models,['s99'])
        arms = model.decisions(ds,tags,self.spec,self.models,self.old)
        np.testing.assert_equal(arms['source'],original['s99','quality'])

    def test_zero_tags(self):
        ds = fixture()
        tags = np.full(len(ds[3]),np.nan)
        arms = model.decisions(ds,tags,self.spec,self.models,self.old)
        for method in arms:
            for arm in arms[method]:
                self.assertFalse(arm['issued'].any())

    def test_scores_ignore_truth(self):
        ds = fixture()
        tags = model.base.sparse.channel(ds,'loss')
        def run():
            out = []
            for _,_,a,b,x,_,_ in model.base.batches(ds,tags):
                out.append(model.screens(a,b,x,self.models,self.old,self.spec['weights']))
            return out
        expected = run()
        ds[2][:,6] = 0.
        ds[2][:,5] = 753.
        ds[3][:,8:16] = 100.
        np.testing.assert_equal(run(),expected)

    def test_ordered(self):
        for method in model.METHODS:
            v = replay.verify(fixture(),self.models,self.old,self.spec,'mixed',method)
            self.assertLess(v['max_error_m'],1.e-6)

    def test_candidate_and_source(self):
        for amount,src in [(-70.,'position'),(-70.,'api'),(0.,'position')]:
            r = replay.Reader(self.models,self.old,self.spec)
            answer = replay.base.replay.replay(r,replay.base.demo(amount,src,'crossing'))
            if amount and src=='position':
                self.assertAlmostEqual(answer['displacement_m'],amount)
                self.assertAlmostEqual(answer['release_s'],6.6)
                self.assertEqual(answer['status'],'candidate')
            else:
                self.assertIsNone(answer)

    def test_validation(self):
        for field in ('count','net','cut','source','original'):
            spec = copy.deepcopy(self.spec)
            if field=='net':
                spec['weights']['net'][0][1][0] = np.inf
            elif field=='source':
                spec[field] = ''
            elif field=='original':
                spec['cuts']['source']['cut'] += 1.
            else:
                spec['cuts']['direction'][field] = 9 if field=='count' else np.nan
            with self.assertRaises(ValueError):
                model.validate(spec)
