import copy
import json
import unittest

import numpy as np

from . import image_local as model
from . import image_local_stream as replay
from . import image_cache as cache
from . import image_epoch_stream as stream


class LocalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net = model.context.validate(json.loads(model.context.MODEL.read_text()))
        cls.spec = model.validate(json.loads(model.MODEL.read_text()),cls.net)

    def test_disjoint_panels(self):
        a,b = [model.repeat.SPLITS[k] for k in (model.repeat.CACHE,model.repeat.LOCAL)]
        self.assertEqual(a[0],b[0])
        self.assertEqual(a[1],cache.SEEDS['test'])
        self.assertEqual(b[1],cache.SEEDS['local'])
        self.assertLessEqual(a[1]+a[2],b[1])

    def test_previous_thresholds(self):
        prior = json.loads(cache.MODEL.read_text())
        for name in model.METHODS:
            old = prior if name=='broad' else self.net
            np.testing.assert_allclose(model.cutoff(self.spec,name,'external','strict'),
                                       old['cuts'][name]['several'],rtol=0.,atol=1.e-10)

    def test_equality_of_unmodified_panel(self):
        for key in model.METHODS:
            for budget in model.RATES:
                self.assertEqual(model.cutoff(self.spec,key,'matched',budget,'original'),
                                 model.cutoff(self.spec,key,'natural',budget))

    def test_larger_control_set(self):
        for method in model.METHODS:
            for budget in model.RATES:
                high = np.array(model.cutoff(self.spec,method,'worst',budget))
                for case in cache.BROAD:
                    low = model.cutoff(self.spec,method,'matched',budget,case)
                    self.assertTrue(np.all(high>=low))

    def test_missing_scenario(self):
        with self.assertRaises(ValueError):
            replay.Reader(self.net,self.spec,policy='matched')
        with self.assertRaises(ValueError):
            model.cutoff(self.spec,'hard','matched','strict','inferred')
        with self.assertRaises(ValueError):
            replay.Reader(self.net,self.spec,method='unknown')

    def test_model_identity(self):
        net = copy.deepcopy(self.net)
        net['weights']['hard']['mean'][0] += .01
        with self.assertRaises(ValueError):
            model.validate(self.spec,net)

    def test_invalid_threshold(self):
        bad = copy.deepcopy(self.spec)
        bad['cuts']['five']['matched']['pair']['wide'][0] = np.nan
        with self.assertRaises(ValueError):
            model.validate(bad,self.net)

    def test_replay_only_uses_api_time(self):
        items = list(replay.cached.demo(100.,.3,500.,0))
        for key in model.METHODS:
            r = replay.Reader(self.net,self.spec,method=key)
            old = stream.replay(r,items)
            r.reset()
            changed = [dict(e,sample=-100.) if 'release' in e else e for e in items]
            self.assertEqual(old,stream.replay(r,changed))
            if key=='broad':
                self.assertIsNotNone(old)

    def test_no_late_rescore(self):
        items = list(replay.cached.demo(100.,.3,500.,0))
        r = replay.Reader(self.net,self.spec)
        early = stream.replay(r,items[:100])
        self.assertIsNone(early)
        result = stream.replay(r,items[100:])
        self.assertAlmostEqual(result['release_s'],8.6)
        self.assertEqual(len(r.recent),5)
        r.reset()
        self.assertFalse(r.recent)

    def test_frozen_and_consensus_parity(self):
        for key in ('short','joint','consensus','frozen'):
            values = [stream.replay(r,replay.cached.demo(100.,.3,500.,0))
                      for r in (replay.Reader(self.net,self.spec,key,'external'),
                                replay.history.Reader(self.net,key,'several'))]
            self.assertEqual(values[0],values[1])
