import math
import unittest

from .exposure_pair import predict
from .exposure_pair_report import audit,error_mm,evaluate,summarize


def frame(t,key=1):
    obs = dict(track=key,eye_enu=[0,0,0],ray_enu=[math.cos(t),math.sin(t),0])
    return dict(t=t,observations=[obs])


class ExposurePairTests(unittest.TestCase):
    def test_clock_interpolation(self):
        frames = [frame(i*.03) for i in range(5)]
        result, = predict(frames,.105)
        self.assertEqual(result['samples'],5)
        target = [1000*math.cos(.105),1000*math.sin(.105),0]
        for method in ('pair','five'):
            self.assertLess(error_mm(target,[0,0,0],result[method]),20)
        self.assertEqual(error_mm(target,[0,0,0],result['current']),14999)

    def test_no_report_position_or_type(self):
        frames = [frame(i*.03) for i in range(5)]
        result = predict(frames,.111)
        for f in frames:
            f['observations'][0].update(model='other',visual_model='other',range_m=2500)
        self.assertEqual(result,predict(frames,.111))

    def test_history_breaks(self):
        for change in ('track','eye','missing'):
            frames = [frame(0),frame(.03)]
            obs = frames[0]['observations'][0]
            if change=='track':
                obs['track'] = 2
            elif change=='eye':
                obs['eye_enu'] = [1,0,0]
            else:
                frames[0]['observations'] = []
            result, = predict(frames,.015)
            self.assertEqual(result['samples'],1)
            self.assertEqual(result['five'],result['current'])
        self.assertFalse(predict([frame(.07)],.0))
        self.assertEqual(predict([frame(0),frame(.08)],.07)[0]['samples'],1)
        with self.assertRaises(ValueError):
            predict([frame(.1),frame(.11)],.09)

    def test_labels_used_only_to_score(self):
        clip = dict(actor='A',eye=[0,0,0],optical=[frame(0),frame(.03)],targets=[['B'],['A']])
        row, = evaluate(clip,[.015],[[1,0,0]])
        self.assertEqual(row['status'],'unverified')
        self.assertNotIn('five',row)
        clip['targets'][0] = ['A']
        row, = evaluate(clip,[.015],[[1,0,0]])
        self.assertEqual(row['status'],'verified')
        self.assertEqual(row['pair'],row['five'])

    def test_archive(self):
        self.assertEqual(audit(),23040)
        with self.assertRaisesRegex(ValueError,'missing packet'):
            list(summarize([],['clip']))
