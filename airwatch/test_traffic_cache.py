"""Synthetic secondary-crop tests. No footage, meshes or training needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

import numpy as np

from . import traffic_cache as cache
from .recordings import MODELS
from .weather_data import TRAIN,VALIDATION,TEST


class TrafficCacheTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.groups = [TRAIN[0]]
        run = TRAIN[0]+'_departure'
        folder = root/run/'one'
        folder.mkdir(parents=True)
        (folder.parent/'request.json').write_bytes(b'{}')
        for name in ('trial.json','film.json','timestamps.csv','Live.mp4'):
            (folder/name).write_bytes(name.encode())
        self.dest = root/'traffic'/cache.recipe_hash().hexdigest()/run/'one.npz'
        self.old = root/'traffic'/run/'one.npz'
        times = np.repeat([0.,.1,.2,.2,.3,.4,.95,1.15],2)
        self.pixels = np.arange(112*192,dtype='u1').reshape(112,192)
        def frames(step):
            self.assertEqual(step,2)
            for i in range(0,len(times),step):
                yield i,self.pixels+i
        self.rec = SimpleNamespace(path=folder,times=times,crop=lambda f:f,frames=Mock(side_effect=frames),
                                   lenses={0:SimpleNamespace(model=1,k=[0.])})
        self.candidates = {}
        for j,name in enumerate(MODELS[1:]):
            target = dict(state=np.zeros((len(times),6)),center=np.tile([95.5,55.5],(len(times),1)),
                          size=np.tile([64.,20.],(len(times),1)),aspect=np.arange(len(times))-30.)
            valid = np.zeros(len(times),bool)
            if j<2:
                valid[:] = True
                valid[14-4*j] = False
            self.candidates[name] = target,valid
        self.eligible = Mock(return_value=[(self.rec,MODELS[0],self.candidates)])
        self.masks = Mock(return_value=np.full((2,56,96),255,'u1'))
        mocks = patch.multiple(cache,ROOT=root,eligible=self.eligible,masks=self.masks)
        mocks.start()
        self.addCleanup(mocks.stop)

    def test_geometry_timing_and_resume(self):
        cache.prepare(self.groups)
        data, = cache.batches(self.groups)
        # Both actors share a sweep. Held frames, short intervals, occlusions
        # and the first frame after a camera gap cannot supply extra examples.
        np.testing.assert_array_equal(data['frame'],[4,4,10,14])
        np.testing.assert_array_equal(data['y'],[1,2,1,2])
        np.testing.assert_array_equal(data['t'],[.2,.2,.4,1.15])
        np.testing.assert_array_equal(data['aspect'],[-26.,-26.,-20.,-16.])
        self.assertEqual(set(data['clip']),{TRAIN[0]+'_departure/one'})
        self.assertEqual(data['raw'].shape,(4,2,112,192))
        self.assertEqual(data['mask'].shape,(4,2,56,96))
        np.testing.assert_array_equal(data['raw'][0,0],self.pixels+4)
        self.assertEqual(data['raw'][0,1,0,0],4)
        key = cache.fingerprint(self.groups)
        cache.prepare(self.groups)
        self.assertEqual(key,cache.fingerprint(self.groups))
        self.rec.frames.assert_called_once_with(2)
        self.assertEqual(self.masks.call_count,4)

    def test_empty_capture_is_resumable(self):
        for _,valid in self.candidates.values():
            valid[:] = False
        cache.prepare(self.groups)
        self.assertTrue(self.dest.exists())
        cache.prepare(self.groups)
        self.assertEqual(list(cache.batches(self.groups)),[])
        self.rec.frames.assert_not_called()

    def test_no_implicit_build_or_wrong_split(self):
        for groups in ([],self.groups*2,*([g] for g in VALIDATION+TEST)):
            with self.assertRaises(ValueError):
                cache.prepare(groups)
            with self.assertRaises(ValueError):
                cache.fingerprint(groups)
        self.eligible.assert_not_called()
        with self.assertRaises(FileNotFoundError):
            list(cache.batches(self.groups))
        self.rec.frames.assert_not_called()

    def test_reject_changed_capture_and_crops(self):
        cache.prepare(self.groups)
        with np.load(self.dest,allow_pickle=False) as bundle:
            data = dict(bundle)
        data['raw'][0,0,0,0] ^= 1
        np.savez(self.dest,**data)
        with self.assertRaisesRegex(ValueError,'contents changed'):
            cache.fingerprint(self.groups)
        data['y'][0] = 0
        np.savez(self.dest,**data)
        with self.assertRaisesRegex(ValueError,'secondary aircraft'):
            next(cache.batches(self.groups))
        (self.rec.path/'Live.mp4').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'provenance'):
            cache.prepare(self.groups)
        self.rec.frames.assert_called_once_with(2)

    def test_invalid_masks_do_not_publish(self):
        self.masks.return_value.fill(0)
        with self.assertRaisesRegex(ValueError,'invalid secondary'):
            cache.prepare(self.groups)
        self.assertFalse(self.dest.exists())

    def test_legacy_compatibility_requires_identical_features(self):
        cache.prepare(self.groups)
        self.old.parent.mkdir(parents=True,exist_ok=True)
        self.old.write_bytes(self.dest.read_bytes())
        key = cache.fingerprint(self.groups)
        cache.verify_legacy_crops(key,self.groups)
        with self.assertRaisesRegex(ValueError,'manifest'):
            cache.verify_legacy_crops('unrelated',self.groups)
        with np.load(self.old,allow_pickle=False) as f:
            changed = dict(f)
        changed['raw'][0,0,0,0] ^= 1
        np.savez(self.old,**changed)
        with self.assertRaisesRegex(ValueError,'legacy crop differs'):
            cache.verify_legacy_crops(key,self.groups)


if __name__=='__main__':
    unittest.main()
