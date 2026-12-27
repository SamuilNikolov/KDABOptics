import unittest

from .label_support import Support,compare


def frame(t,model=None,track=1):
    return dict(frame=round(30*t),pts_s=t,detections=[dict(track=track,model=model,box=[0,0,10,4])])


def release(rule,t,model='A320neo',track=1):
    return rule.step(frame(t,model,track),frame(t))['detections'][0]['model']


class SupportTests(unittest.TestCase):
    def test_history(self):
        rule = Support()
        self.assertIsNone(release(rule,0.))
        self.assertIsNone(release(rule,.1,None))
        self.assertEqual(release(rule,.2),'A320neo')
        self.assertIsNone(release(rule,.3,'C172P'))
        self.assertIsNone(release(rule,.4,'C172P',2))
        self.assertEqual(release(rule,.5,'C172P',2),'C172P')
        self.assertIsNone(release(rule,1.1,'C172P',2))

    def test_cannot_carry_or_invent(self):
        rule = Support(1)
        row = frame(.1,'DA62')
        miss = frame(.1)
        miss['detections'] = []
        self.assertIsNone(rule.step(row,miss)['detections'][0]['model'])
        self.assertEqual(row['detections'][0]['model'],'DA62')
        self.assertIsNone(release(rule,.2,None))

    def test_exclusive(self):
        row = frame(.1,'DA62')
        row['detections'].append(dict(row['detections'][0],track=2))
        out = Support(1).step(row,frame(.1))
        self.assertEqual([d['model'] for d in out['detections']],['DA62',None])
        row['detections'][1]['track'] = 1
        with self.assertRaises(ValueError):
            Support().step(row,frame(.1))

    def test_stream(self):
        rows = [frame(t,'DA62') for t in [0.,.1,.2]]
        proposals = [frame(t) for t in [0.,.1,.2]]
        counts = compare(rows,proposals)
        self.assertEqual(counts,dict(frames=3,original=3,support_1=3,support_2=2,support_3=1))
        for invalid in (proposals[:-1],rows,proposals[::-1],proposals+[frame(.3)]):
            with self.assertRaises(ValueError):
                compare(rows,invalid)
        with self.assertRaises(ValueError):
            compare([],[])
