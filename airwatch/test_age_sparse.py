import unittest

import numpy as np

from .age_exposures import Exposures,evaluate
from .age_sparse import diagnose,recover
from .test_age_exposures import sample
from .twin_stream import Dual,demo,review


class SparseTimingTests(unittest.TestCase):
    def test_both_scores_use_only_prefix(self):
        first,update,audit,frames = sample()
        first['estimate'] = update['estimate_m']
        audit['fixes'][6][2][0] += .8
        reference = evaluate(first,update,audit,Exposures(frames),extended=True)
        audit['fixes'].append(None)
        audit['views'].append(None)
        actual = diagnose(first,update,audit)
        self.assertEqual(actual['status'],'scored')
        self.assertAlmostEqual(actual['constant_margin'],reference['scores']['sparse'],places=8)
        self.assertAlmostEqual(actual['flexible_margin'],reference['scores']['spline_sparse'],places=8)

    def test_ambiguous_broadside_fails_closed(self):
        v = np.array([[40.,0.,0.]]*4)
        views = [(i,[1.,0.,0.],1.) for i in range(4)]
        self.assertIsNone(recover(views,v))
        first,update,audit,_ = sample()
        audit['views'] = [None]*12
        self.assertEqual(diagnose(first,update,audit)['status'],'insufficient_bearings')

    def test_opt_in_does_not_change_position_or_release(self):
        events = demo('diamond','combined')
        original = list(review(Dual('DEMO'),events))
        result = list(review(Dual('DEMO'),events,age_fit=True))
        self.assertEqual(len(result),3)
        for r,ref in zip(result,original,strict=True):
            diagnostic = r.pop('age_fit')
            self.assertEqual(diagnostic['status'],'scored')
            self.assertEqual(r,ref)
        no_camera = [e for e in events if e['kind']!='frame']
        self.assertEqual(list(review(Dual('DEMO'),no_camera,age_fit=True)),[])
