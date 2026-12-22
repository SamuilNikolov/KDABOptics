import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import numpy as np

from optics import axes
from .fixed_views import pinhole,map_points
from .mount_replay import simulate
from .mount_motion import (WIDTH,HEIGHT,SENSOR,BORDER,Stabilizer,virtual,transform,rotated,
                           residual,extract,expose,movement)


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.source = pinhole(1920,1080,6.,[.4,12.,3.],axes(227,-.65))
        self.lens = virtual(self.source)

    def test_actual_rays_and_scene_units(self):
        pixels = np.array([[0,0],[1200,700],[630,273],[440,360]],float)
        self.assertEqual(movement(0),(0,0))
        for elapsed in (0.,.05,.12,2.24,9.95):
            actual = rotated(self.lens,elapsed)
            rays,ok = actual.rays(pixels)
            self.assertTrue(ok.all())
            projected,ok = self.source.project(self.source.eye+100*rays)
            self.assertTrue(ok.all())
            H = transform(self.source,self.lens,elapsed)
            np.testing.assert_allclose(map_points(H,pixels+BORDER),projected,rtol=0,atol=1.e-5)
            np.testing.assert_allclose(actual.R@actual.R.T,np.eye(3),atol=1.e-10)
            self.assertAlmostEqual(np.linalg.det(actual.R),-1.)
        self.assertEqual(self.lens.w,WIDTH)
        self.assertEqual(self.lens.h,HEIGHT)
        np.testing.assert_array_equal(self.lens.R,self.source.R)
        np.testing.assert_allclose(residual(self.source,self.lens,transform(self.source,self.lens,0.),[0,0]),
                                   [0.,0.],atol=1.e-8)

    def test_guard_band_for_full_schedule(self):
        for t in np.arange(540)/30:
            H = transform(self.source,self.lens,t)
            center,corner = residual(self.source,self.lens,H,(0.,0.))
            self.assertLess(corner,BORDER-1)
            self.assertLessEqual(center,corner)

    def test_static_and_known_translation(self):
        image = np.random.default_rng(123).integers(0,256,(SENSOR[1],SENSOR[0],3),dtype=np.uint8)
        moved = np.roll(image,(-4,8),axis=(0,1))
        for method in ('phase','flow'):
            engine = Stabilizer(method)
            self.assertEqual(engine.observe(image)[0],(0.,0.))
            np.testing.assert_allclose(engine.observe(image)[0],[0.,0.],atol=.02)
            shift,score,ok = engine.observe(moved)
            self.assertTrue(ok)
            np.testing.assert_allclose(shift,[8.,-4.],atol=.15)
            np.testing.assert_allclose(engine.observe(image)[0],[0.,0.],atol=.02)
        np.testing.assert_array_equal(extract(moved,(8.,-4.)),extract(image,(0.,0.)))

    def test_invalid_motion_and_low_texture(self):
        image = np.zeros((SENSOR[1],SENSOR[0],3),'u1')
        for method in ('phase','flow'):
            engine = Stabilizer(method)
            engine.observe(image)
            shift,_,ok = engine.observe(image)
            self.assertFalse(ok)
            self.assertEqual(shift,(0.,0.))
        for shift in [(16,0),(0,float('nan')),(1,2,3)]:
            with self.assertRaises(ValueError):
                extract(image,shift)
        with self.assertRaises(ValueError):
            expose(image,np.eye(3))
        with self.assertRaises(ValueError):
            movement(-.1)
        with self.assertRaises(ValueError):
            virtual(self.lens)
        with self.assertRaises(ValueError):
            Stabilizer('reference')

    def test_reference_registration_reduces_error(self):
        active = np.random.default_rng(90).integers(0,256,(1080,1920,3),dtype=np.uint8)
        active = cv2.GaussianBlur(active,(9,9),2.)
        image = expose(active,transform(self.source,self.lens,0.))
        H = transform(self.source,self.lens,.108)
        moved = expose(active,H)
        self.assertGreater(residual(self.source,self.lens,H,(0.,0.))[0],4.)
        for method in ('phase','flow'):
            engine = Stabilizer(method)
            engine.observe(image)
            shift,_,ok = engine.observe(moved)
            self.assertTrue(ok)
            self.assertLess(residual(self.source,self.lens,H,shift)[1],1.)

    def test_replay_excludes_labels_padding_and_motion_truth(self):
        film = np.zeros((1130,1920,3),'u1')
        film[1080:] = 255
        rec = SimpleNamespace(scene=np.array([5.,5.033]),lenses={0:self.source},
                              frames=lambda **kwargs:enumerate([film,film]),crop=lambda frame:frame[:1080])
        for mode in ('steady','moving','phase','flow'):
            engine = Mock()
            engine.step.return_value = []
            records = simulate(rec,mode,self.lens,engine)
            self.assertEqual(len(records),2)
            for call,t,row in zip(engine.step.call_args_list,rec.scene,records,strict=True):
                (view,clock),kwargs = call
                self.assertFalse(kwargs)
                self.assertEqual(clock,t)
                self.assertEqual(list(view),[0])
                self.assertEqual(view[0].shape,(HEIGHT,WIDTH,3))
                self.assertFalse(view[0].any())
                self.assertTrue(all(row[k]>=0 for k in ('filter_ms','synth_ms','compute_ms')))
            self.assertEqual(records[1]['accepted'],mode in ('steady','moving'))
