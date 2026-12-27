import unittest

import cv2
import numpy as np

from .primary_proposal import Primary,select
from .primary_score import evaluate,verify
from .footage_score import LABELS
from .sky_proposal import components,from_edges,propose


class PrimaryTests(unittest.TestCase):
    def test_priorities(self):
        small = dict(width_px=35,height_px=12)
        big = dict(width_px=200,height_px=55)
        middle = dict(width_px=100,height_px=30)
        self.assertEqual(select(1000,[middle],[big],[small]),[big])
        self.assertEqual(select(1000,[],[middle],[small,big]),[small])
        self.assertEqual(select(1000,[small],[middle],[]),[])

    def test_camera_history(self):
        im = np.full((340,1200,3),220,np.uint8)
        cv2.rectangle(im,(300,170),(550,220),(40,40,40),-1)
        data = components(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY))
        self.assertEqual(propose(im,True),from_edges(*data,strict=True))
        self.assertEqual(propose(im,treeline=True),from_edges(*data,treeline=True))
        reader = Primary()
        for t in (0.,.1,.2,2.):
            rows = reader.step(dict(time_s=t),im)
            self.assertEqual(len(rows),1)
            self.assertIsNone(rows[0]['model'])
        self.assertEqual(reader.epochs,2)

    def test_alignment(self):
        rows = [dict(frame=i,pts_s=i*.04,detections=[]) for i in (0,3)]
        check = dict(sampled=2,frames=6,stride=3,rows={},sha256='same',dimensions=[5,6])
        self.assertEqual(verify(rows,check)[2],[0.,.12])
        with self.assertRaises(ValueError):
            verify(rows[::-1],check)
        with self.assertRaises(ValueError):
            verify(rows,dict(check,rows=dict(unresolved=1)))

    def test_counts(self):
        n = 0
        for clip,labels in LABELS.items():
            rows = [dict(frame=k,detections=[dict(box=v[2],model=None)]) for k,v in labels.items()]
            count = evaluate(clip,rows)
            self.assertEqual(count['localized'],len(labels))
            self.assertEqual(count['unmatched'],0)
            n += count['positives']
        self.assertEqual(n,61)
        empty = evaluate('accra',(dict(frame=i,detections=[]) for i in range(30,1100,90)))
        self.assertEqual((empty['negatives'],empty['false_boxes']),(12,0))
