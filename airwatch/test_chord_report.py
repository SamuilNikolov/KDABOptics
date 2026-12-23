import unittest

from .chord_report import aggregate,panel
from .chord_trial import METHODS


class PairTests(unittest.TestCase):
    def test_matched_quiet_support(self):
        def arm(value,baseline):
            rows = []
            for case,vel in [('nominal',baseline),('side5',value)]:
                for k,x in zip(('span','rate_span'),vel,strict=True):
                    rows.append(dict(method=k,position='noisy',intervals=10,case=case,
                                     status='absent' if x is None else 'verified',
                                     expected=[5. if case=='side5' else 0.,0.],
                                     value=None if x is None else [x,0.]))
            return dict(panel(dict(clip='WX_Heavy_departure_DA42'),rows))['noisy','side5',10,'span']
        g = aggregate([arm([5.,3.],[1.,1.]),arm([5.,1.],[0.,0.]),arm([5.,None],[1.,None]),
                       arm([0.,4.],[0.,0.]),arm([5.,1.],[3.,0.])])
        self.assertEqual((g['common'],g['both'],g['gain'],g['loss']),(3,1,1,1))
        self.assertEqual((g['paired'],g['detected_accurate'],g['matched_n']),(3,3,4))

    def test_wrong_link_never_credits_accuracy(self):
        rows = [dict(method=k,position='delay',intervals=5,case=c,status='wrong',
                     value=[5.,0.],expected=[5.,0.]) for k in METHODS for c in ('nominal','side5')]
        for key,item in panel(dict(clip='WX_Heavy_departure_DA42'),rows):
            self.assertTrue(item['raw'])
            self.assertFalse(item['flag'] or item['paired'])
            self.assertIsNone(item['error'])
