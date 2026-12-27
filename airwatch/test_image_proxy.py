import json
import unittest

import numpy as np

from . import image_proxy as model
from . import image_proxy_stream as replay
from .test_image_sparse import fixture


class ProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = model.defense.band.load_models()
        cls.spec = model.defense.validate(json.loads(model.defense.MODEL.read_text()))

    def test_fresh_seeds(self):
        panels = model.defense.repeat
        role,start,n = panels.SPLITS[panels.PROXY]
        self.assertEqual((role,n%40),('test',0))
        self.assertNotEqual(model.SALT,model.defense.SALT)
        for key,(_,i,k) in {**panels.SPLITS,**panels.study.SETS}.items():
            if key!=panels.PROXY:
                self.assertTrue(i+k<=start or start+n<=i)

    def test_substitution_does_not_mutate(self):
        ds = fixture()
        ds[3][:,8] = ds[3][:,9]+2.
        original = tuple(x.copy() for x in ds)
        clean,_,_ = model.simulate(ds,'clean')
        for name in model.CHANNELS:
            tags,flag,caught = model.simulate(ds,name)
            np.testing.assert_array_equal(np.isnan(tags),np.isnan(clean))
            np.testing.assert_allclose(tags[~flag],clean[~flag])
            if name in model.FRACTIONS:
                self.assertTrue(flag.all())
                np.testing.assert_allclose(tags,clean+2.*model.FRACTIONS[name])
            for a,b in zip(ds,original,strict=True):
                np.testing.assert_equal(a,b)
        with self.assertRaises(ValueError):
            model.simulate(ds,'invalid')

    def test_mixed_quality(self):
        ds = fixture()
        reports = np.tile(ds[-1],(500,1))
        sub = ds[0],np.full(500,len(ds[-1])),ds[2],reports
        a,b,c = [model.simulate(sub,k) for k in ('mix01','mix05','mix20')]
        self.assertTrue((~a[1]|b[1]).all() and (~b[1]|c[1]).all())
        self.assertTrue((b[1]&~b[2]).any())
        self.assertTrue((~b[1]&b[2]).any())
        np.testing.assert_equal(model.simulate(sub,'api05')[1],b[1])

    def test_filter(self):
        t = np.array([np.nan,1.,2.,3.,4.])
        api = np.array([0.,1.05,2.15,3.25,3.95])
        flag = np.array([False,False,False,True,True])
        np.testing.assert_allclose(model.filter_tags(t,api,'trust'),t)
        np.testing.assert_allclose(model.filter_tags(t,api,'min100'),[np.nan,np.nan,2.,3.,np.nan])
        np.testing.assert_allclose(model.filter_tags(t,api,'min200'),[np.nan,np.nan,np.nan,3.,np.nan])
        np.testing.assert_allclose(model.filter_tags(t,api,'flagged',suspect=flag),
                                   [np.nan,1.,2.,np.nan,np.nan])
        for policy in ('flagged','incomplete','other'):
            with self.assertRaises(ValueError):
                model.filter_tags(t,api,policy)

    def test_total_withholding(self):
        ds = fixture()
        raw,flag,caught = model.simulate(ds,'age10')
        tags = model.filter_tags(raw,ds[3][:,1],'flagged',suspect=flag)
        self.assertTrue(np.isnan(tags).all())
        for out in model.outcomes(ds,tags,self.models,self.spec).values():
            self.assertFalse(out['control'].any())
            self.assertFalse(out['forward']['issued'].any())
            self.assertFalse(out['backward']['issued'].any())

    def test_future_cannot_revise(self):
        ds = fixture()
        for scenario in model.CHANNELS:
            raw,flag,caught = model.simulate(ds,scenario)
            for policy in model.POLICIES:
                risk = caught if policy=='incomplete' else flag
                values = model.filter_tags(raw,ds[3][:,1],policy,suspect=risk)
                for i in range(1,len(raw)):
                    prefix = model.filter_tags(raw[:i],ds[3][:i,1],policy,suspect=risk[:i])
                    np.testing.assert_equal(prefix,values[:i])

    def test_explicit_sources(self):
        models,band = model.defense.guard.load_models()
        for source in replay.SOURCES:
            reader = replay.Reader(models,band,self.spec)
            first = replay.stream.replay(reader,replay.demo(-100.,source))
            self.assertEqual(bool(first),source=='position')
        reader = replay.Reader(models,band,self.spec)
        self.assertIsNone(replay.stream.replay(reader,replay.defense.previous.demo(-100.,0.)))
        with self.assertRaises(ValueError):
            replay.stream.replay(replay.Reader(models,band,self.spec),replay.demo(0.,'not-known'))

    def test_sequential(self):
        models,band = model.defense.guard.load_models()
        for policy in ('flagged','incomplete'):
            for channel in ('mix05','burst','age10'):
                stats = replay.verify(fixture(),models,band,self.spec,channel,policy)
                self.assertLess(stats['max_score_difference'],1.e-6)
