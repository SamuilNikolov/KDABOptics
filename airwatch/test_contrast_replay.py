from itertools import permutations
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock,patch

import cv2
import numpy as np

from . import contrast_replay as replay
from .images import Sweep


class ContrastTests(TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(12)
        self.image = self.rng.integers(0,256,(135,255,3),dtype=np.uint8)

    def test_permutation_symmetry_and_buffer_lifetime(self):
        image = self.image
        copy = image.copy()
        for mode in ('midrange','midrange_local'):
            convert = replay.Monochrome(mode)
            result = convert(image)
            expected = result.copy()
            if mode=='midrange':
                lo = image.min(axis=2).astype(float)
                hi = image.max(axis=2).astype(float)
                np.testing.assert_array_equal(result,np.rint((lo+hi)/2))
            for order in permutations(range(3)):
                np.testing.assert_array_equal(convert(image[:,:,order]),expected)
            convert(255-image)
            convert(image[::2,::2])
            np.testing.assert_array_equal(result,expected)
            np.testing.assert_array_equal(convert(image),expected)
        np.testing.assert_array_equal(image,copy)

    def test_luma_control_matches_original_motion_history(self):
        a,b = Sweep('slow_search'),Sweep('slow_search')
        convert = replay.Monochrome('luma')
        for i in range(45):
            image = np.roll(self.image,i,axis=1)
            a.update(image,i/30)
            b.update(convert(image),i/30)
        for x,y in zip(a.raw,b.raw,strict=True):
            np.testing.assert_array_equal(x,y)
        for x,y in zip(a.short_planes(),b.short_planes(),strict=True):
            np.testing.assert_array_equal(x,y)

    def test_monochrome_neutral_and_validation(self):
        gray = self.image[:,:,0]
        mono = cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)
        for suffix in ('','_local'):
            convert = replay.Monochrome('midrange'+suffix)
            np.testing.assert_array_equal(convert(mono),replay.Monochrome('luma'+suffix)(mono))
            for invalid in [gray,mono.astype(float),mono[:,:,:2]]:
                with self.assertRaises(ValueError):
                    convert(invalid)
        with self.assertRaises(ValueError):
            replay.Monochrome('unknown')

    def test_replay_observes_only_cropped_sensor_and_time(self):
        video = np.zeros((1100,1920,3),np.uint8)
        video[1080:] = 255
        rec = SimpleNamespace(scene=np.array([3.,3.1]),crop=lambda f:f[:1080],
                              frames=lambda **kw:enumerate([video,video]))
        engine = Mock()
        engine.step.return_value = []
        frames = replay.simulate(rec,'midrange',engine)
        for call,frame,t in zip(engine.step.call_args_list,frames,rec.scene,strict=True):
            (images,clock),kwargs = call
            self.assertFalse(kwargs)
            self.assertEqual(clock,t)
            self.assertEqual(list(images),[0])
            self.assertEqual(images[0].shape,(1080,1920))
            self.assertFalse(images[0].any())
            self.assertGreaterEqual(frame['filter_ms'],0.)
            self.assertGreaterEqual(frame['compute_ms'],0.)

    def test_controlled_order(self):
        rec = SimpleNamespace(path=replay.STORE/'mock')
        rows = [(f'case{i}','phase','paint',rec) for i in range(20)]
        with patch.object(replay,'inventory',return_value=rows),patch.object(replay,'protocol',return_value={
                'camera':{},'baseline':{},'analyzer':{},'dependencies':{}}), \
             patch.object(replay,'read'),patch.object(replay,'verify_source'),patch.object(replay,'input_hashes'):
            plan = replay.manifest()
        self.assertTrue(plan['analyzer']['reference_gates'])
        order = plan['design']['order']
        self.assertEqual(len(order),80)
        for i in range(0,len(order),4):
            self.assertEqual(len({clip for clip,m in order[i:i+4]}),1)
            self.assertCountEqual([m for clip,m in order[i:i+4]],replay.MODES)
        for j in range(4):
            self.assertCountEqual([m for clip,m in order[j::4]],replay.MODES*5)
