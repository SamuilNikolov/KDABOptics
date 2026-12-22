"""Check scale consistency, fixed motion evidence and fixed-localization comparisons."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import cv2
import numpy as np

from .refine import patch
from .run import Analyzer
from .shape import native_gray,PairedShape,OutlineHistory
from .uhd_replay import OUTLINES,summarize


class OutlineSamplingTests(unittest.TestCase):
    def test_native_single_point(self):
        rng = np.random.default_rng(813)
        image = rng.integers(0,255,(270,480,3),dtype=np.uint8)
        for x,y,w in ((236.25,130.75,260),(12,14,220)):
            ref = cv2.cvtColor(patch(image,x,y,w),cv2.COLOR_BGR2GRAY)
            np.testing.assert_array_equal(native_gray(image,(x,y),w,'point'),ref)

    def test_physical_grid(self):
        src = np.arange(112*192,dtype=np.uint8).reshape(112,192)
        expected = cv2.resize(src,(96,56),interpolation=cv2.INTER_AREA)
        np.testing.assert_array_equal(native_gray(src,(95.5,55.5),128,'grid'),expected)
        # With a linear intensity ramp the grid has the same center as a single sample.
        ramp = np.tile(np.arange(240,dtype=np.uint8),(150,1))
        for mode in ('grid','point'):
            sample = native_gray(ramp,(119.5,74.5),128,mode)
            np.testing.assert_allclose(sample,patch(ramp,119.5,74.5,128),atol=1)

    def test_only_luminance_changes(self):
        model = PairedShape.__new__(PairedShape)
        OutlineHistory.__init__(model)
        model.primary,model.secondary = Mock(),Mock()
        for head in (model.primary,model.secondary):
            head.predict.return_value = (None,np.array([1.,0.,0.,0.,0.]))
        box = SimpleNamespace(center=np.array([119.25,74.5]),width=132.)
        tr = SimpleNamespace(history=[(1.,box)],ident=1)
        planes = np.zeros((50,80),'u1'),np.arange(4000,dtype='u1').reshape(50,80)
        sensor = np.full((150,240,3),83,'u1')
        model.step(planes,1.,tr,1/3)
        gray,motion = model.primary.predict.call_args.args
        self.assertFalse(np.any(gray))
        self.assertGreater(motion.max(),0)
        for i,mode in enumerate(('grid','point')):
            model.step(planes,1.1+i*.1,tr,1/3,sensor=sensor,sampling=mode)
            for head in (model.primary,model.secondary):
                g,d = head.predict.call_args.args
                np.testing.assert_array_equal(d,motion)
                self.assertTrue(np.all(g==83))
        with self.assertRaises(ValueError):
            model.step(planes,2.,tr,1/3,sampling='point')

    def test_missing_pair(self):
        with self.assertRaisesRegex(ValueError,'paired silhouettes'):
            Analyzer({0:SimpleNamespace(w=3840)},normalize=True,sweep='rank',outline_sampling='point')

    def test_reject_moving_bearing(self):
        groups = {k:[dict(frame=0,found=True,angle=.02,candidate='DA42')] for k in OUTLINES}
        reports = {k:dict(timed_frames=1,found=1,visual_correct=0,ms50=1,ms95=2,over_30hz_budget=0)
                   for k in OUTLINES}
        groups['point'][0].update(visual_identified=True,visual_correct=True)
        reports['point']['visual_correct'] = 1
        self.assertEqual(list(summarize(groups,reports,OUTLINES))[1]['gains'],1)
        groups['grid'][0]['angle'] = .019
        with self.assertRaisesRegex(ValueError,'bearing'):
            list(summarize(groups,reports,OUTLINES))
