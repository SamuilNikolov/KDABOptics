import unittest

from .optical_demo import combine,paired,summarize


BOX = [0,0,8,6]
GEN = [dict(score=.95,box=BOX)]
TYPE = [dict(model='A320neo',box=[0,0,4,6])]
RAW = dict(frame=0,pts_s=.01,detections=GEN)
NONE = dict(frame=0,pts_s=.01,detections=[])


class DemoTest(unittest.TestCase):
    def test_threshold(self):
        r = combine(GEN,[],TYPE)
        self.assertEqual((r['prediction'],r['type_iou']),('A320neo',.5))

    def test_different_object(self):
        r = combine(GEN,[],[dict(model='B739',box=[3,3,13,13])])
        self.assertIsNone(r['prediction'])

    def test_conflict(self):
        r = combine(GEN,[],TYPE+[dict(model='C172P',box=BOX)])
        self.assertEqual(r['type_status'],'conflict')
        self.assertIsNone(r['prediction'])

    def test_absent(self):
        self.assertEqual(combine(GEN,[],None)['type_status'],'unavailable')
        self.assertIsNone(combine([],[],TYPE)['prediction'])
        self.assertIsNone(combine([],TYPE,[])['score'])

    def test_invalid(self):
        for boxes in (GEN+GEN,[dict(box=BOX,score=float('nan'))],[dict(box=BOX,score=.49)]):
            with self.assertRaises(ValueError):
                combine(boxes,[],TYPE)

    def test_bad_pair(self):
        for stream in ([],[dict(NONE,pts_s=.02)],[dict(NONE,frame=3)]):
            with self.assertRaises(ValueError):
                list(paired([RAW],stream))

    def test_matched_coverage_not_correctness(self):
        rows = list(paired([RAW],[NONE],[dict(NONE,detections=TYPE)]))
        for box,expected in ((BOX,1),([20,20,28,26],0)):
            result = summarize('example',rows,{0:('test','C172P',box)})
            self.assertEqual(result['typed_proposals'],1)
            self.assertEqual(result['typed_on_located'],expected)
