from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import cv2
import numpy as np

from .fixed_views import axes,homography,pinhole,virtual,map_points,sample,WIDTH,HEIGHT
from .fixed_replay import simulate


class FixedViewsTests(unittest.TestCase):
    def setUp(self):
        self.src = pinhole(1920,1080,9.5,[1,2,3],axes(232.34,-.59))
        self.rec = SimpleNamespace(lenses={0:self.src})

    def test_resize_matches_pixel_centers_and_bilinear_reference(self):
        alt,H,bound = virtual(self.rec,'resize')
        pts = np.array([[0,0],[52,15],[959,539]])
        np.testing.assert_allclose(map_points(H,pts),2*pts+.5,atol=1e-8)
        self.assertAlmostEqual(bound,2)
        image = np.zeros((1080,1920,3),'u1')
        image[::2,1::2] = [40,72,240]
        np.testing.assert_array_equal(sample(image,H),cv2.resize(image,(WIDTH,HEIGHT)))
        self.assertEqual((alt.lenses[0].w,alt.lenses[0].h),(960,540))
        self.assertEqual(self.rec.lenses[0].w,1920)

    def test_fixed_view_matches_independent_world_rays(self):
        alt,H,bound = virtual(self.rec,'fixed')
        pixels = np.array([[0.,0.],[0.,539.],[959.,539.],[959.,0.],[430.5,202.75],[479.5,269.5]])
        rays,_ = alt.lenses[0].rays(pixels)
        expected,ok = self.src.project(self.src.eye+500*rays)
        self.assertTrue(ok.all())
        np.testing.assert_allclose(map_points(H,pixels),expected,atol=1e-5,rtol=0)
        self.assertGreater(bound,1)
        self.rec.lenses[0] = pinhole(1920,1080,6,[1,2,3],axes(234.94,-.71))
        other,_,_ = virtual(self.rec,'fixed')
        np.testing.assert_array_equal(other.lenses[0].R,alt.lenses[0].R)
        self.assertEqual(other.lenses[0].f,alt.lenses[0].f)

    def test_unrecorded_pixels_and_upsampling_rejected(self):
        for yaw,fov,reason in [(239,5,'beyond'),(52,5,'behind'),(232.34,4,'enlarge')]:
            with self.assertRaisesRegex(ValueError,reason):
                homography(self.src,pinhole(960,540,fov,[1,2,3],axes(yaw,-.59)))
        with self.assertRaisesRegex(ValueError,'centers'):
            homography(self.src,pinhole(960,540,5,[1,2,4],self.src.R))
        with self.assertRaises(ValueError):
            sample(np.zeros((1122,1920,3),'u1'),np.eye(3))

    def test_inference_gets_transformed_sensor_and_clock_only(self):
        _,H,_ = virtual(self.rec,'fixed')
        film = np.zeros((1122,1920,3),'u1')
        film[1080:] = 255
        self.rec.scene = np.array([1.,1.1])
        self.rec.frames = lambda **kw:enumerate([film,film])
        self.rec.crop = lambda frame:frame[:1080]
        engine = Mock()
        engine.step.return_value = []
        result = simulate(self.rec,H,engine)
        self.assertEqual([x['frame'] for x in result],[0,1])
        for call,t in zip(engine.step.call_args_list,self.rec.scene,strict=True):
            view,clock = call.args
            self.assertEqual(clock,t)
            self.assertEqual(list(view),[0])
            self.assertEqual(view[0].shape,(540,960,3))
            self.assertFalse(view[0].any())
            self.assertFalse(call.kwargs)
