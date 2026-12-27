import unittest
from unittest.mock import patch

from . import canberra as test
from .footage_score import score


class HeldClipTests(unittest.TestCase):
    def test_annotations(self):
        self.assertEqual(len(test.LABELS),15)
        for frame,box in test.BOXES.items():
            x,y,r,b = box
            self.assertTrue(0<=x<r<=1280 and 0<=y<b<=720 and frame%3==0)
        exact = [dict(frame=i,detections=[dict(box=b,model=None)]) for i,b in test.BOXES.items()]
        counts = score(exact,test.LABELS)
        self.assertEqual([counts[k]['localized'] for k in ('sky','terrain','ground')],[3,7,5])

    def test_replay_contract(self):
        empty = [dict(frame=i,pts_s=i/30,detections=[]) for i in test.BOXES]
        with patch.object(test,'load',return_value=('same',empty,dict(elapsed_s=.5))):
            results = list(test.study(None))
        self.assertEqual(len(results),24)
        self.assertTrue(all(r['missed']==r['targets'] for r in results))
