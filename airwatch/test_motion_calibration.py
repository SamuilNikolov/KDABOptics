"""Small normalization checks with synthetic crops only."""
import argparse
from copy import deepcopy
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import unittest

import cv2
import numpy as np

from .motion_calibration import ratios,training_source
from .motion_delta import check_tracks,settings
from .shape import BUNDLE,Shape,segment_input,motion_option
from .run import Analyzer
from .mask_transfer import apply_windows,summarize
from .images import Sweep
from .material_trials import COATS


class MotionCalibration(unittest.TestCase):
    def test_motion_pair_settings(self):
        base = dict(pair=['mask','head'],crop_mode='polarity',name='base',actors=['DA42'],phases=['landing'])
        changed = dict(base,motion_scale=.64)
        self.assertEqual(settings(base,None),settings(changed,.64))
        self.assertIn('motion_scale',changed)
        for wrong in (base,dict(changed,crop_mode='native'),dict(changed,pair=None)):
            with self.assertRaises(ValueError):
                settings(wrong,.64)

    def test_all_track_geometry_required(self):
        a = dict(track=1,center_px=[1.,2.],anchor_px=[1.,2.],width_px=100,height_px=10,
                 ray_enu=[1.,0.,0.],visual_model='DA42')
        base = [dict(frame=0,t=5.,observations=[a,dict(a,track=2)])]
        variant = deepcopy(base)
        variant[0]['observations'][1]['visual_model'] = None
        self.assertEqual(check_tracks(base,variant),2)
        variant[0]['observations'][1]['width_px'] += .001
        with self.assertRaises(ValueError):
            check_tracks(base,variant)
        variant[0]['observations'].pop()
        with self.assertRaises(ValueError):
            check_tracks(base,variant)

    def test_opt_in_primary_only(self):
        lens = SimpleNamespace(model=1,spec={'fov':8},w=1920)
        opts = dict(pair=[BUNDLE/'mask.onnx',BUNDLE/'outline.onnx'],crop_mode='polarity')
        subject = Analyzer({0:lens},motion_scale=.65,**opts)
        self.assertEqual(subject.shape.primary.motion_scale,.65)
        self.assertIsNone(subject.shape.secondary.motion_scale)
        baseline = Analyzer({0:lens},**opts)
        self.assertIsNone(baseline.shape.primary.motion_scale)
        with self.assertRaises(ValueError):
            Analyzer({0:lens},method='cnn',motion_scale=.65)
        with self.assertRaises(ValueError):
            Analyzer({0:lens,1:lens},motion_scale=.65)

    def test_cli_scale(self):
        p = argparse.ArgumentParser()
        motion_option(p)
        self.assertIsNone(p.parse_args([]).motion_scale)
        self.assertEqual(p.parse_args(['--motion-scale','.65']).motion_scale,.65)
        for s in ('0','nan','-1','inf'):
            with self.assertRaises(SystemExit),redirect_stderr(StringIO()):
                p.parse_args(['--motion-scale',s])

    def test_unchanged_rank_residual(self):
        raw,rank = Sweep('basic'),Sweep('rank')
        rng = np.random.default_rng(12)
        for i in range(45):
            frame = rng.integers(0,256,(56,96,3),dtype='u1')
            planes = raw.update(frame,i/30)
            rank.update(frame,i/30)
            if planes is not None:
                np.testing.assert_array_equal(planes,rank.raw)

    def test_all_stock_windows_transfer(self):
        class Model:
            calls = 0
            def predict(self,g,d):
                self.calls += 1
                self.crop = g.copy()
                mask = np.zeros_like(g,bool)
                mask[24:32,24:72] = True
                return mask,np.array([0.,.7,.3,0.,0.])
        branches = {k:Model() for k in ('primary','independent','secondary')}
        image = np.arange(96*56,dtype='u1').reshape(56,96)
        boxes = [dict(track=i,center_px=[48.+i,28.],width_px=64.) for i in (2,3)]
        batches = {c:{15:apply_windows((image,image),boxes,branches)} for c in COATS}
        self.assertTrue(all(m.calls==10 for m in branches.values()))
        np.testing.assert_array_equal(branches['primary'].crop,branches['independent'].crop)
        with self.assertRaises(ValueError):
            apply_windows((image,image),boxes*2,branches)
        mask,_ = batches['blue'][15][3]['primary']
        batches['blue'][15][3]['primary'] = (mask,np.array([0.,.4,.6,0.,0.]))
        batches['white'][15][3]['secondary'] = (mask*False,None)
        scores = {(r['coat'],r['branch']):r for r in summarize(batches,{15:3},'DA42')}
        self.assertEqual(scores['blue','primary']['shift50'],-.6)
        self.assertEqual(scores['blue','primary']['iou50'],1)
        self.assertEqual(scores['blue','independent']['shift50'],0)
        self.assertEqual(scores['white','primary']['valid_pairs'],1)
        self.assertEqual(scores['white','primary']['common'],0)
        self.assertIsNone(scores['white','primary']['shift50'])
        self.assertEqual(next(summarize(batches,{15:None},'DA42'))['stock_localized'],0)
        for track in batches.values():
            track[30] = track[15]
        self.assertEqual(next(summarize(batches,{15:3,30:2},'DA42'))['abs_shift50'],0.)

    def test_unchanged_default(self):
        rng = np.random.default_rng(54)
        g,d = rng.integers(0,256,(2,56,96),dtype=np.uint8)
        for polarity in (True,False):
            gray = g.astype('f')
            if polarity:
                gray -= 127.5
            hp = gray-cv2.blur(gray,(7,7),borderType=cv2.BORDER_REPLICATE)
            gain = 1/max(3.,float(cv2.meanStdDev(hp)[1][0,0]))
            old = np.stack([hp*gain,d.astype('f')*(.55*gain)],dtype=np.float32).clip(-5,5)
            np.testing.assert_array_equal(segment_input(g,d,polarity),old)
            for scale in (.2,1.,7.):
                x = segment_input(g,d,polarity,scale)
                self.assertEqual(x.dtype,np.float32)
                np.testing.assert_array_equal(x[0],old[0])

    def test_independent_motion_and_zero(self):
        g = (np.indices((56,96)).sum(0)%2*255).astype('u1')
        d = np.full_like(g,20)
        zero = np.zeros_like(g)
        a = segment_input(g,d,True,.7)
        b = segment_input(zero,d,True,.7)
        np.testing.assert_array_equal(a[1],b[1])
        np.testing.assert_allclose(a[1],.55*.7,rtol=1.e-6)
        np.testing.assert_array_equal(a[0],-segment_input(255-g,d,True,.7)[0])
        np.testing.assert_array_equal(segment_input(g,zero,True,.7)[1],zero)
        self.assertFalse(np.array_equal(segment_input(g,d,True)[1],segment_input(zero,d,True)[1]))
        for scale in (0,-.5,np.inf,np.nan):
            with self.assertRaises(ValueError):
                Shape(motion_scale=scale)

    def test_central_crops_only(self):
        raw = np.full((3,2,112,192),255,dtype=np.uint8)
        raw[:,:,28:84,48:144] = 0
        raw[0,1,28:84,48:144] = 6
        raw[1,1,28:84,48:144] = 12
        np.testing.assert_allclose(list(ratios(raw)),[2.,4.])
        with self.assertRaises(ValueError):
            list(ratios(raw[:,:,:56,:96]))
        for group in ('WX_Heavy','WX_ReserveLight','CoatStep'):
            with self.assertRaisesRegex(ValueError,'training sources'):
                training_source(Path(group+'_landing/one'),group,'landing')
