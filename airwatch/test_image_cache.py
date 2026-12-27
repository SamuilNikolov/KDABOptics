import copy
import json
import unittest

import numpy as np

from . import image_cache as model
from . import image_cache_results as results
from . import image_geometry_trials as repeat
from .image_cache_stream import Reader,demo,stream


def toy():
    ns = np.full(9,16,dtype=np.uint16)
    r = np.zeros((144,19))
    r[:,1] = np.tile(np.arange(16),9)
    r[:,0] = r[:,1]+.4
    r[:,2] = np.arange(len(r))
    r[:,5] = r[:,2]+20.
    r[:,9] = r[:,1]-.3
    r[:,15] = r[:,2]
    r[:,16] = 2.*r[:,2]
    return np.array([16]),ns,np.zeros((16,17)),r


class CacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))

    def test_panel_scope(self):
        before = dict(repeat.study.SETS)
        with repeat.registered(repeat.CACHE) as key:
            role,start,n = repeat.study.SETS[key]
            self.assertEqual(role,'test')
            self.assertGreaterEqual(start,sum(repeat.DESIGN[1:]))
            self.assertEqual(n,200)
        self.assertEqual(before,repeat.study.SETS)

    def test_source_and_clocks(self):
        ds = toy()
        for k in model.CASES:
            _,ns,_,x = model.variant(ds,k,'test')
            pos = x[:,2].astype(int)
            self.assertEqual(pos.tolist(),x[:,15].tolist())
            self.assertTrue(np.all(x[:,16]==2.*pos))
            self.assertTrue(np.all(x[:,0]>=ds[3][pos,0]))
            self.assertTrue(np.all(x[:,0]==x[:,1]+.4))
            self.assertTrue(np.all(pos//16==np.repeat(np.arange(9),ns)))
            if k!='reverse':
                self.assertTrue((np.diff(pos)>=0).all())
            if k.startswith('unique'):
                self.assertTrue((np.diff(pos)>0).all())

    def test_velocity_only_mismatch(self):
        ds = toy()
        a = model.variant(ds,'pair','test')[3]
        b = model.variant(ds,'position','test')[3]
        np.testing.assert_array_equal(a[:,2:5],b[:,2:5])
        np.testing.assert_array_equal(a[:,5],a[:,2]+20.)
        np.testing.assert_array_equal(b[:,5],ds[3][:,5])
        self.assertTrue((a[:,5]!=b[:,5]).any())

    def test_no_future_cache(self):
        ds = toy()
        altered = copy.deepcopy(ds)
        altered[3][8:,2:8] += 1000.
        for k in ('deep','hold','reverse','train_one','train_many'):
            # A deduplicated prefix can contain fewer than eight records.
            def prefix(source):
                _,ns,_,x = model.variant(source,k,'fit')
                episode = x[:ns[0]]
                return episode[episode[:,1]<8.]
            np.testing.assert_array_equal(prefix(ds),prefix(altered))

    def test_matched_schedules(self):
        for split in ('fit','cal','test'):
            u = model.settings(180,split)
            np.testing.assert_array_equal(u[:,:18],model.settings(18,split))
            self.assertTrue(np.all(u[:,:9]==u[:,:1]))
        self.assertFalse(np.array_equal(model.settings(18,'fit'),model.settings(18,'test')))

    def test_repeat_age(self):
        idx = np.array([0,0,0,0,1,1,1])
        v = np.array([1,2,2,3,3,3,4])[:,None]
        t = np.array([0.,1.,2.,6.,0.,1.,9.])
        a = model.since_repeat(idx,v,t)
        np.testing.assert_array_equal(a,[np.inf,np.inf,0.,4.,np.inf,0.,8.])

    def test_quiet_close(self):
        x = np.zeros((3,32))
        e = model.evidence(x,np.array([0.,4.,8.]),self.spec['weights'])
        self.assertTrue((e['history'][0]>0.).all())
        self.assertFalse(e['quiet8'][0][:2].any())
        np.testing.assert_array_equal(e['quiet8'][0][2],e['history'][0][2])
        np.testing.assert_array_equal(e['quiet4'][0][1:],e['history'][0][1:])

    def test_no_epoch_required(self):
        events = list(demo(100.,.3,500.,0))
        old = stream.replay(Reader(self.spec),events)
        self.assertIsNotNone(old)
        for item in events:
            if 'api' in item:
                item['sample'] = -500.
        self.assertEqual(old,stream.replay(Reader(self.spec),events))

    def test_repeated_capture_and_reset(self):
        r = Reader(self.spec,'quiet8','original')
        stream.replay(r,demo(0.,.3,500.,2))
        self.assertAlmostEqual(r.last_repeat,6.6)
        r.reset()
        self.assertTrue(np.isneginf(r.last_repeat))
        self.assertIsNone(r.first)
        self.assertIsNone(r.penultimate)

    def test_baseline(self):
        ref = model.base.validate(json.loads(model.base.MODEL.read_text()))
        self.assertEqual(self.spec['weights']['history'],ref['weights']['history'])
        np.testing.assert_allclose(self.spec['cuts']['history']['original'],
                                   ref['cuts']['history']['strict'],atol=1.e-10,rtol=0.)

    def test_onset_follows_payload(self):
        ds = toy()
        ds[3][:,15] = np.where(ds[3][:,1]>5.,11.,0.)
        initial = results.first_displaced(ds)
        self.assertTrue(np.all(initial==6.4))
        for k in model.CASES:
            start = results.first_displaced(model.variant(ds,k,'test'))
            self.assertTrue(np.all(start>=initial))

    def test_invalid_input(self):
        for key in ('invalid',''):
            with self.assertRaises(ValueError):
                model.variant(toy(),key,'fit')
            with self.assertRaises(ValueError):
                Reader(self.spec,key)
        bad = copy.deepcopy(self.spec)
        bad['cuts']['quiet4']['several'][0] = -1.
        with self.assertRaises(ValueError):
            model.validate(bad)
