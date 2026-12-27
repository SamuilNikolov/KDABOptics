import unittest
from pathlib import Path

from . import coco_air as air


class GenericTests(unittest.TestCase):
    def test_digest(self):
        with self.assertRaises(ValueError):
            air.load(Path(__file__))

    def test_coverage(self):
        self.assertEqual(list(air.windows(640,480)),[(0,0,640,480)])
        for n in (641,720,1080,1280,1920):
            x = air.origins(n,640)
            self.assertEqual(x[0],0)
            self.assertEqual(x[-1]+640,n)
            self.assertTrue(all(0<b-a<=480 for a,b in zip(x,x[1:])))

    def test_alignment(self):
        self.assertEqual(sum(len(v) for v in air.CLIPS.values() if v),76)
        self.assertIsNone(air.CLIPS['accra'])

    def test_duplicates(self):
        x = dict(box=[0,0,100,20],score=.5)
        y = dict(box=[1,1,101,20],score=.7)
        z = dict(box=[200,200,300,220],score=.3)
        self.assertEqual(air.suppress([x,y,z]),[y,z])
