import copy
import json
import unittest

import numpy as np

from . import image_defense as model
from . import image_defense_results as report
from . import image_defense_stream as replay
from .test_image_sparse import fixture


class DefenseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models,cls.band = model.guard.load_models()
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))

    def test_separate_seeds(self):
        panels = model.repeat
        role,start,n = panels.SPLITS[panels.DEFENSE]
        self.assertEqual((role,n%40),('test',0))
        self.assertNotIn(model.SALT,model.PANELS.values())
        self.assertNotIn('extreme',model.TRAIN)
        for key,(_,i,k) in {**panels.SPLITS,**panels.study.SETS}.items():
            if key!=panels.DEFENSE:
                self.assertTrue(i+k<=start or start+n<=i)

    def test_validate(self):
        for key in ('models','sd','beta','cuts'):
            spec = copy.deepcopy(self.spec)
            if key=='models':
                spec[key][0] = 'changed'
            elif key=='cuts':
                spec[key]['local']['joint']['strict'] = -100.
            else:
                spec['weights'][key][0] = np.inf
            with self.assertRaises(ValueError):
                model.validate(spec)
        with self.assertRaises(ValueError):
            replay.Reader(self.models,self.band,self.spec,'unknown')

    def test_fit(self):
        y = np.arange(100)%2
        x = np.tile(y[:,None],(1,len(model.FEATURES)))
        with self.assertRaises(ValueError):
            model.fit(x,np.zeros(len(y)))
        w = model.fit(x,y)
        score = model.band.weight.normalized(x,w)@w['beta']
        self.assertTrue((score[y==0]<0.).all())
        self.assertTrue((score[y==1]>0.).all())

    def test_no_label_inputs(self):
        ds = fixture()
        before = model.candidate(ds,'loss',self.models,model.SALT)
        ds[3][:,15] = -123.
        ds[2][:,6] = 0.
        ds[2][:,5] = 888.
        after = model.candidate(ds,'loss',self.models,model.SALT)
        for a,b in zip(before,after,strict=True):
            def scores(arm):
                return model.scores(arm['x'],arm['evidence'],self.spec['weights'])
            np.testing.assert_equal(a['issued'],b['issued'])
            np.testing.assert_equal(scores(a),scores(b))

    def test_wide_and_strict_nesting(self):
        calls = model.candidate(fixture(),'loss',self.models,model.SALT)
        out = dict(report.evaluate_calls(calls,self.spec))
        self.assertEqual(len(out),27)
        for cal in model.PANELS:
            for method in model.METHODS:
                for side in ('forward','backward'):
                    strict = out[cal,method,'strict'][side]['issued']
                    wide = out[cal,method,'wide'][side]['issued']
                    self.assertFalse((strict&~wide).any())

    def test_no_second_chance(self):
        first = replay.previous.stream.replay(
            replay.Reader(self.models,self.band,self.spec),replay.previous.demo(-70.,0.))
        self.assertEqual(first['status'],'indeterminate')
        self.assertAlmostEqual(first['release_s'],7.6)
        self.assertLess(first['score_margin'],0.)
        reader = replay.Reader(self.models,self.band,self.spec)
        for x,dt,expected in [(0.,.9,'indeterminate'),(-100.,0.,'discrepancy'),(-100.,.6,'discrepancy')]:
            reader.reset()
            a = replay.previous.stream.replay(reader,replay.previous.demo(x,dt))
            self.assertEqual(a['status'],expected)

    def test_fixed_controls_unchanged(self):
        ds = fixture()
        tags = model.band.sparse.channel(ds,'loss')
        ref = model.guard.assess(ds,tags,self.models,self.band)
        out = dict(report.evaluate_calls(model.candidate(ds,'loss',self.models,model.SALT),self.spec))
        for k in ('padded600','padded900','original'):
            np.testing.assert_equal(out['fixed',k,'default'],ref[k])

    def test_stream(self):
        for method in model.METHODS:
            stats = replay.verify(fixture(),self.models,self.band,self.spec,
                                  'loss',method,'external','strict')
            self.assertEqual(stats['issued'],[0,1,1])
            self.assertLess(stats['max_score_difference'],1.e-6)
