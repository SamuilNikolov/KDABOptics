import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import cv2
import numpy as np

from .background_flow import template,transfer
from .reference_trials import projection
from .registration_screen import audit
from .register_frame import main,FixedCenter
from .resection import calibration
from .skyline_dynamic import blend_ray,warp
from .test_reference_transfer import camera,horizon


class BackgroundTracking(unittest.TestCase):
    def test_fixed_center_selects_once(self):
        c=camera()
        textured=horizon()
        blank=textured*0
        contour=FixedCenter(c,textured)
        self.assertTrue(contour.skyline)
        self.assertIsNone(contour.update(blank).lens)
        self.assertIsNotNone(contour.update(textured).lens)
        sparse=FixedCenter(c,blank)
        self.assertFalse(sparse.skyline)
        self.assertIsNone(sparse.update(textured).lens)

    def test_register_file(self):
        with TemporaryDirectory() as td:
            a,b,c,d=[Path(td)/name for name in ('ref.json','a.png','b.png','target.json')]
            a.write_text(json.dumps(calibration(camera())))
            img=horizon()
            b.write_bytes(cv2.imencode('.png',img)[1].tobytes())
            c.write_bytes(cv2.imencode('.png',img*0)[1].tobytes())
            with patch('sys.argv',['register',str(a),str(b),str(c),str(d),'--method','skyline']):
                with self.assertRaises(SystemExit) as e:
                    main()
                self.assertEqual(e.exception.code,2)
                self.assertFalse(d.exists())
                c.write_bytes(b.read_bytes())
                main()
                self.assertAlmostEqual(json.loads(d.read_text())['cameras']['cam0']['f_px'],
                                       camera().f,delta=1.)

    def test_steady(self):
        c=camera()
        src=horizon()
        rng=np.random.default_rng(4122)
        src[478:]=rng.integers(0,255,size=src[478:].shape,dtype=np.uint8)
        ref=template(c,src)
        result=transfer(c,ref,src)
        self.assertEqual(result.status,'accepted')
        np.testing.assert_allclose(projection(result.lens),projection(c),atol=.1)

    def test_empty(self):
        c=camera()
        blank=horizon()*0
        ref=template(c,blank)
        self.assertEqual(transfer(c,ref,blank).status,'sparse')
        with self.assertRaises(ValueError):
            transfer(c,ref,blank[:500])
        with self.assertRaises(ValueError):
            template(c,blank[:500])

    def test_causal(self):
        a,b,c=camera(),camera(),camera()
        b.f*=1.04
        c.f*=1.05
        p=np.array([811.,410.])
        history={30:a,33:b,36:c}
        earlier=blend_ray(history,34,p,buffered=False)
        later=blend_ray(history,34,p,buffered=True)
        self.assertGreater(np.linalg.norm(earlier-later),.00001)
        history[36]=None
        self.assertIsNone(blend_ray(history,34,p,buffered=True))
        np.testing.assert_array_equal(earlier,blend_ray(history,34,p,buffered=False))
        self.assertIsNone(blend_ray(history,32,p,buffered=False))
        self.assertIsNone(blend_ray(history,37,p,buffered=True))

    def test_warp_period(self):
        c=camera()
        np.testing.assert_allclose(warp(c,0.),np.eye(3),atol=1.e-8)
        m=warp(c,2.)
        self.assertTrue(np.isfinite(m).all())
        self.assertFalse(np.allclose(m,np.eye(3)))

    def test_no_contrast(self):
        blank=np.zeros((160,256),np.uint8)
        frames=[(blank,(10,40,100,120))]*3
        stats=audit(frames)
        self.assertEqual(stats['adjacent'],2)
        self.assertEqual(stats['contour_candidates']+stats['feature_candidates'],0)
        with self.assertRaises(ValueError):
            audit(frames[:1])
        with self.assertRaises(ValueError):
            audit([(blank,(90,1,10,10))]*2)

    def test_subject_veto(self):
        img=cv2.resize(horizon(),(640,360))
        stats=audit([(img,(0,0,640,360))]*2)
        self.assertEqual(stats['max_columns'],0)
        self.assertEqual(stats['max_links'],0)
