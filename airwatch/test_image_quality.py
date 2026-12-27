import copy
import json
import unittest

import numpy as np

from . import image_quality as model
from . import image_quality_results as report
from . import image_quality_stream as replay
from .test_image_sparse import fixture


class QualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = model.band.load_models()
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))

    def test_panel_separation(self):
        p = report.repeat
        role,start,n = p.SPLITS[p.QUALITY]
        self.assertEqual((role,start,n),('test',model.SALT,120))
        for k,(_,i,size) in {**p.SPLITS,**p.study.SETS}.items():
            if k!=p.QUALITY:
                self.assertTrue(i+size<=start or start+n<=i)

    def test_sensitivity(self):
        raw = np.array([1.,2.,3.,4.,5.,np.nan])
        swapped = np.array([True,True,True,False,False,False])
        u = np.array([.899,.989,.999,.009,.3,.4])
        before = raw.copy()
        for key,left,rejected in [('blind',3,0),('discard',3,1),('s90',2,1),
                                  ('s99',1,1),('s999',1,1),('perfect',0,0)]:
            tags,flags,summary = model.filter_source(raw,swapped,u,key)
            self.assertEqual(summary['missed'],left)
            self.assertEqual(summary['rejected_good'],rejected)
            self.assertEqual(summary['retained'],left+2-rejected)
            np.testing.assert_equal(tags[~flags],raw[~flags])
            self.assertTrue(np.isnan(tags[flags]).all())
        np.testing.assert_equal(raw,before)

    def test_source_independent_of_clock_jump(self):
        ds = fixture()
        ds[3][6:,13] = .3
        for base,fault in [('clean','reset'),('mix05','both')]:
            x,flag,u = model.simulate(ds,base,91)
            y,flag2,u2 = model.simulate(ds,fault,91)
            np.testing.assert_equal(flag,flag2)
            np.testing.assert_equal(u,u2)
            np.testing.assert_allclose(x+2.*ds[3][:,13],y)

    def test_untrusted_sources(self):
        for key in replay.proxy.SOURCES:
            r = replay.Reader(self.models,self.spec,method='agreement')
            answer = replay.replay.replay(r,replay.demo(-70.,key,'crossing'))
            if key=='position':
                self.assertAlmostEqual(answer['displacement_m'],-70.)
                self.assertAlmostEqual(answer['release_s'],6.6)
                self.assertEqual(answer['status'],'candidate')
            else:
                self.assertIsNone(answer)
        r = replay.Reader(self.models,self.spec)
        with self.assertRaises(ValueError):
            r.report(1.,1.,0.,[0.]*3,[1.]*3,time_source='wrong')

    def test_no_source_is_unknown(self):
        r = replay.Reader(self.models,self.spec,method='agreement')
        self.assertIsNone(replay.replay.replay(r,replay.replay.demo(-70.,2.8)))
        self.assertIsNone(r.previous)

    def test_held_matches(self):
        r = replay.Reader(self.models,self.spec,method='agreement')
        for event in replay.demo(-70.,'position','crossing'):
            if 'arrival' in event:
                r.frame(**event)
            else:
                if event['api']==6.:
                    event['time_source'] = 'receipt'
                r.report(**event)
        self.assertAlmostEqual(r.first['release_s'],7.6)
        self.assertAlmostEqual(r.first['displacement_m'],-70.)

    def test_no_labels_used(self):
        ds = fixture()
        tags = model.sparse.channel(ds,'loss')
        def run():
            out = []
            for _,_,a,b,x,_,_ in model.batches(ds,tags):
                out.append(model.screens(a,b,x,self.models,self.spec['weights']))
            return out
        expected = run()
        ds[2][:,6] = 0.
        ds[2][:,5] = 321.
        ds[3][:,8:16] = -123.
        np.testing.assert_equal(run(),expected)

    def test_future_does_not_affect_current_score(self):
        ds = fixture()
        tags = model.sparse.channel(ds,'loss')
        def run():
            _,t,a,b,x,_,_ = list(model.batches(ds,tags))[1]
            scores = model.screens(a,b,x,self.models,self.spec['weights'])
            self.assertTrue((scores['quality'][1][t<8.]!=0.).any())
            return x[2][t<8.],{k:z[t<8.] for k,(_,z,_) in scores.items()}
        inputs,before = run()
        ds[3][8:,2] += 90.
        tags[8:] += .2
        new_inputs,after = run()
        np.testing.assert_equal(inputs,new_inputs)
        for k in model.METHODS:
            # The matrix multiply may use different reductions as the batch changes.
            np.testing.assert_allclose(before[k],after[k],atol=1.e-12,rtol=1.e-12)
            cut = self.spec['cuts']['s99'][k]['cut']
            np.testing.assert_equal(abs(before[k])>cut,abs(after[k])>cut)

    def test_sequential(self):
        for method in model.METHODS:
            stats = replay.verify(fixture(),self.models,self.spec,'both','s90','s99',method)
            self.assertLess(stats['max_error_m'],1.e-6)

    def test_validation(self):
        for key in ('count','sd','cut','models'):
            spec = copy.deepcopy(self.spec)
            if key=='sd':
                spec['weights']['sd'][2] = 0.
            elif key=='models':
                spec[key] = []
            else:
                spec['cuts']['s99']['quality'][key] = 9 if key=='count' else np.nan
            with self.assertRaises(ValueError):
                model.validate(spec)
