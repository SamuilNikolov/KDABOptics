import unittest

import cv2
import numpy as np

from optics import Lens,axes
from . import reference_transfer as sift
from . import skyline_transfer as sky
from .reference_trials import motion,projection
from .skyline_dynamic import state,warp


def camera():
    c=Lens(None,dict(size=[1280,720],principal_px=[639.5,359.5],
                     projection=1,fit=1,active_height=720,k=[0.]*4,fov=8.))
    c.R=axes(230.,-1.)
    c.eye=np.array([12.,45.,17.])
    return c


def horizon():
    rng=np.random.default_rng(400)
    x=np.arange(1280)
    y=222.+np.interp(x,x[::18],rng.uniform(-25.,25.,len(x[::18])))
    image=np.where(np.arange(720)[:,None]<y[None,:],200,60).astype(np.uint8)
    return cv2.GaussianBlur(image,(5,5),.8)


class Registration(unittest.TestCase):
    def setUp(self):
        self.lens=camera()
        self.image=horizon()

    def test_zoom_rotation(self):
        src=sky.extract(self.image)
        for matrix in [motion(self.lens,'in'),motion(self.lens,'out'),warp(self.lens,8.1)]:
            target=cv2.warpPerspective(self.image,matrix,(1280,720))
            result,_=sky.transfer(self.lens,src,sky.extract(target))
            self.assertEqual(result.status,'accepted')
            self.assertLess(result.check_rmse,1.)
            points=np.array([[[246.,310.],[600.,380.],[950.,420.]]])
            pred=projection(result.lens)@np.linalg.inv(projection(self.lens))
            np.testing.assert_allclose(cv2.perspectiveTransform(points,pred),
                                       cv2.perspectiveTransform(points,matrix),atol=1.)
            np.testing.assert_array_equal(result.lens.eye,self.lens.eye)

    def test_blank_flat_and_mirror(self):
        ref=sky.extract(self.image)
        self.assertIsNone(sky.transfer(self.lens,ref,sky.extract(self.image[:,::-1]))[0].lens)
        self.assertIsNone(sky.transfer(self.lens,ref,sky.extract(self.image*0))[0].lens)
        flat=self.image.copy()
        flat[:220]=190
        flat[220:]=10
        self.assertEqual(sky.transfer(self.lens,sky.extract(flat),ref)[0].status,'flat')

    def test_hidden_contour_disagreement(self):
        src=sky.extract(self.image)
        altered=src.y.copy()
        altered[(np.arange(1280)*18//1280)%3==1]+=10.
        other=sky.Contour(src.size,altered,src.contrast)
        result,_=sky.transfer(self.lens,other,src)
        self.assertEqual(result.status,'check')
        self.assertIsNone(result.lens)

    def test_resize(self):
        ref=sky.extract(self.image)
        small=cv2.resize(self.image,(960,540))
        accepted,_=sky.transfer(self.lens,ref,sky.extract(small))
        self.assertEqual(accepted.lens.w,960)
        self.assertAlmostEqual(accepted.lens.f/self.lens.f,.75,delta=.002)
        with self.assertRaises(ValueError):
            sift.resized(self.lens,(960,720))

    def test_sift(self):
        rng=np.random.default_rng(295)
        image=self.image.copy()
        for x,y in rng.integers([24,20],[1250,700],size=(600,2)):
            cv2.circle(image,(x,y),int(rng.integers(5,11)),int(rng.integers(0,255)),-1)
        ref=sift.extract(image)
        rec,_=sift.transfer(self.lens,ref,ref)
        self.assertEqual(rec.status,'accepted')
        self.assertAlmostEqual(rec.lens.f,self.lens.f,delta=.01)
        blank=sift.extract(image*0)
        self.assertEqual(sift.transfer(self.lens,blank,ref)[0].status,'sparse')

    def test_invalid(self):
        for f in (sift.extract,sky.extract):
            with self.assertRaises(ValueError):
                f(self.image.astype(float))
        with self.assertRaises(ValueError):
            sift.extract(self.image,exclude=(.7,.3))

    def test_update_holds(self):
        obs={30:1,31:3,33:None,36:2}
        self.assertEqual(state(obs,32,3),1)
        self.assertEqual(state(obs,31,1),3)
        self.assertIsNone(state(obs,34,3))
        self.assertIsNone(state(obs,39,3))
