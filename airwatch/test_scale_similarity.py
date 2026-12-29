import csv
from pathlib import Path
import unittest
from types import SimpleNamespace

import cv2
import numpy as np

from .projective_replay import MODES,order,projection_change
from .scale_challenge import errors
from .scale_similarity import Similarity,least_squares,residual


class SimilarityGeometry(unittest.TestCase):
    def test_disjoint_ideal_control(self):
        from .projective_bound import grids,fit
        lens=SimpleNamespace(center=np.array([639.5,359.5]),w=1280,h=720,f=9000.)
        x,q=grids(lens)
        self.assertEqual((len(x),len(q)),(9,196))
        self.assertFalse(set(map(tuple,x))&set(map(tuple,q)))
        self.assertTrue(all(row[3]<1.e-8 for row in fit(lens,0,x,q)))
        errors={r[0]:r[3] for r in fit(lens,260,x,q)}
        self.assertGreater(errors['scale'],1.)
        self.assertLess(errors['similarity'],.1)
        self.assertEqual(errors['exact'],0.)

    def test_recover_yaw_in_image_plane(self):
        src=np.array([[3.,4.],[100.,-50.],[40.,230.],[50.,60.]])
        h=np.vstack([cv2.getRotationMatrix2D((30.,42.),4.,1.235),[0.,0.,1.]])
        dst=src@h[:2,:2].T+h[:2,2]
        np.testing.assert_allclose(least_squares(src,dst),h,atol=1.e-10)
        np.testing.assert_allclose(residual(h,src,dst),0.,atol=1.e-10)
        with self.assertRaises(ValueError):
            least_squares(np.zeros_like(src),dst)

    def test_camera_change_and_absence(self):
        im=np.random.default_rng(81).integers(0,256,(480,800),dtype=np.uint8)
        im=cv2.GaussianBlur(im,(5,5),1.2)
        h=np.vstack([cv2.getRotationMatrix2D((399.5,239.5),.4,1.225),[0.,0.,1.]])
        h[:2,2]+=[5.2,-2.13]
        frame=cv2.warpPerspective(im,h,(800,480))
        estimate=Similarity(im,(399.5,239.5)).estimate(frame)
        self.assertEqual(estimate.reason,'ok')
        self.assertLess(errors(h,estimate.transform,(800,480))[0],.3)
        blank=np.zeros_like(im)
        self.assertIsNone(Similarity(blank,(399.5,239.5)).estimate(im).transform)

    def test_projective_schedule(self):
        lens=SimpleNamespace(center=np.array([639.5,359.5]),f=9000.)
        np.testing.assert_array_equal(projection_change(lens,0),np.eye(3))
        self.assertTrue(np.linalg.norm(projection_change(lens,260)[2,:2])>0.)
        grid=list(order(range(15)))
        self.assertEqual(len(grid),45)
        self.assertEqual(len(set(grid)),45)
        self.assertEqual(set(m for i,m in grid[::3]),set(MODES))

    def test_matched_aggregates(self):
        root=Path(__file__).resolve().parents[1]/'docs'/'metrics'
        def read(name,fields):
            with (root/name).open(newline='') as f:
                return {tuple(r[k] for k in fields):r for r in csv.DictReader(f,strict=True)}
        old=read('scale_challenge.csv',['sky','case','method'])
        new=read('similarity.csv',['sky','case'])
        self.assertEqual((len(old),len(new)),(30,15))
        for key,r in new.items():
            self.assertEqual(int(r['scheduled']),372 if key[0]=='all' else 186)
            self.assertEqual(int(r['failed'])+int(r['valid']),int(r['scheduled']))
            for rule in ('general','center'):
                v=old[(*key,rule)]
                self.assertEqual(int(v['valid'])+int(v['failed'])+int(v['missing']),int(r['scheduled']))
                self.assertTrue(int(r['shared'])<=int(v['shared'])<=int(v['valid']))
                self.assertEqual(int(v['within_one'])+int(r[rule+'_gained'])-
                                 int(r[rule+'_lost']),int(r['within_one']))
                self.assertLessEqual(int(v['within_one'])+int(v['over_three']),int(v['valid']))
