import unittest
import numpy as np
from .coco_speed import change,packed


class InputTests(unittest.TestCase):
    def test_channels(self):
        image = np.zeros((40,70,3),np.uint8)
        image[:,:,0] = 255
        blob = packed(image)
        self.assertEqual(blob.shape,(1,3,320,320))
        np.testing.assert_allclose(blob[0,:,3,4],[-1,-1,1])

    def test_status(self):
        a = [dict(box=(1,2,3,4))]
        b = [dict(box=(3,2,5,4))]
        self.assertEqual(change(a,b),'moved')
        self.assertEqual(change(a,a),'kept')
        self.assertEqual(change([],a),'extra')
        self.assertEqual(change(a,[]),'lost')
        self.assertEqual(change([],[]),'empty')
