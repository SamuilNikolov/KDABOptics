import unittest

import cv2
import numpy as np

from .rear_match import D,SHAPE,X,Y,error,maps,propose,template
from .rear_review import SEED,schedule


class RearViewTests(unittest.TestCase):
    def test_schedule(self):
        for source in ('bhx','bbu'):
            s=schedule(source)
            self.assertEqual(len(set(s)),24)
            self.assertEqual(sorted(s),s)
        self.assertIn(SEED[1],schedule(SEED[0]))

    def test_horizontal_pair(self):
        image=np.full((120,200),128,np.uint8)
        for x in (50,74):
            cv2.circle(image,(x,60),2,15,-1)
        cv2.circle(image,(62,57),3,40,-1)
        cv2.line(image,(46,55),(78,55),224,1)
        incoming=(50,60,74,60)
        ref=template(image,incoming)
        self.assertEqual(ref[0].shape,SHAPE)
        proposals=propose(image,ref,[D])
        for method in ('combined','appearance','gray','edges'):
            np.testing.assert_allclose(proposals[method].coords(),incoming,atol=1.)
        self.assertEqual(maps(image,ref)[0].shape,(image.shape[0]-SHAPE[0]+1,image.shape[1]-2*X))
        self.assertEqual((X,Y),(18,16))

    def test_landmark_error(self):
        a,b,c=error((2,1,20,0),(0,0,20,0))
        self.assertAlmostEqual(a,5**.5)
        self.assertAlmostEqual(b,a/20)
        self.assertAlmostEqual(c,325**.5/20.-1.)
        with self.assertRaises(ValueError):
            error((1,4,0,4),(10,2,20,2))
        with self.assertRaises(ValueError):
            template(np.zeros((60,60),np.uint8),(20,30,40,30))
