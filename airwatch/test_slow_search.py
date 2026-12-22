"""The split search must preserve normal silhouette input and long motion detections."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import numpy as np

from .images import Sweep
from .run import Analyzer
from .sweep_delta import track_digest,validate


class SlowSearchTests(unittest.TestCase):
    def test_split_matches_both_controls(self):
        rng = np.random.default_rng(582)
        long,short,combined = Sweep('slow'),Sweep('rank'),Sweep('slow_search')
        clock = 0.
        for fps in (30,24,60,10):
            clock += 1.
            for i in range(94):
                image = rng.integers(0,255,(50,100,3),dtype=np.uint8)
                clock += (2 if i in (7,18,30) else 1)/fps
                base = long.update(image,clock)
                short.update(image,clock)
                search = combined.update(image,clock)
                planes = combined.short_planes()
                if base is None:
                    self.assertIsNone(search)
                    self.assertIsNone(planes)
                    continue
                np.testing.assert_array_equal(base[1],search[1])
                np.testing.assert_array_equal(long.raw[1],combined.raw[1])
                np.testing.assert_array_equal(short.raw[1],planes[1])
                self.assertIs(combined.raw[0],planes[0])

    def test_short_residual_only_reaches_silhouette(self):
        lens = SimpleNamespace(model=1,spec={'fov':8},w=100,h=50)
        with patch('airwatch.run.Shape'),patch('airwatch.run.describe',return_value=None):
            engine = Analyzer({0:lens},sweep='slow_search')
            engine.search.planes = object()
            detector_planes = engine.search.planes
            engine.search.detect = lambda im,t:[]
            engine.tracker.step = lambda t,boxes:[SimpleNamespace(ident=2),SimpleNamespace(ident=3)]
            with patch.object(engine.search.sweep,'short_planes') as short:
                engine.step({0:np.zeros((50,100),'u1')},.5)
                short.assert_called_once()
                self.assertIs(engine.search.planes,detector_planes)
                self.assertEqual(engine.shape.step.call_count,2)
                for call in engine.shape.step.call_args_list:
                    self.assertIs(call.args[0],short.return_value)
        with self.assertRaises(ValueError):
            Analyzer({0:lens},sweep='slow_search',method='cnn')

    def test_distinct_treatments(self):
        def settings(sweep):
            return dict(sweep=sweep,history=6),1920,False,False
        validate(settings('rank'),settings('slow_search'),'search')
        validate(settings('slow'),settings('slow_search'),'outline')
        with self.assertRaises(ValueError):
            validate(settings('rank'),settings('slow_search'),'outline')

    def test_geometry_hash_excludes_labels(self):
        o = dict(track=2,center_px=[10,5],anchor_px=[9,6],width_px=7,height_px=3,
                 ray_enu=[1.,0.,0.],visual_model=None)
        frames = [dict(frame=0,t=4.,observations=[o])]
        before = track_digest(frames)
        o['visual_model'] = 'DA62'
        self.assertEqual(before,track_digest(frames))
        o['rechecked'] = True
        self.assertNotEqual(before,track_digest(frames))
        frames[0]['observations'] = []
        self.assertNotEqual(before,track_digest(frames))
