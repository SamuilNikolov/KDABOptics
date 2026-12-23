import unittest

import numpy as np

from .range_campaign import validate
from .range_report import paired,aggregate
from .range_trial import CASES,HZ,Monitor,intervention,score
from .test_range_monitor import packets
from collections import defaultdict


def replay(change,wrong=None):
    frames = defaultdict(list)
    monitor = Monitor()
    labels = set()
    for p in packets(change):
        if p.frame!=wrong:
            labels.add((p.frame,1))
        for r in monitor.push(p):
            frames[r['half'],r['method']].append(r)
    return list(score(frames,labels,4.,4.,8.))


class RangeTrialTests(unittest.TestCase):
    def test_mismatch_cannot_count(self):
        for wrong in (None,19):
            result = replay(100.,wrong)
            arm = next(r for r in result if r['half']==3 and r['method']=='trend' and r['rule']=='joint')
            self.assertEqual(arm['onset_error_s'],0.)
            self.assertEqual(arm['verified'],wrong is None)
            self.assertEqual(arm['known_alert'],wrong is None)
            if wrong is not None:
                self.assertIsNone(arm['known_m'])
                self.assertEqual(arm['known_status'],'wrong_track')
            else:
                self.assertAlmostEqual(arm['known_m'],100.)

    def test_receipt_guard(self):
        rows = []
        for case in CASES:
            expected = -int(case[6:]) if case.startswith('radial') else 0
            for r in replay(expected):
                rows.append(dict(r,case=case,expected_m=expected))
        validate(dict(seed=1),rows)
        arm = dict(actor='A',phase='landing',coat='blue',width=1920,method='guarded')
        panel = list(paired(dict(seed=1,clip='sample'),arm,rows))
        result = aggregate([r for r in panel if r['case']=='radial100' and r['rule']=='joint'])
        self.assertEqual(result['correct_sign'],9)
        self.assertEqual(result['within_quarter'],9)
        self.assertEqual(result['peak_error_m_n'],9)
        with self.assertRaises(ValueError):
            validate(dict(seed=0),rows)
        rows[-1]['early'] = True
        with self.assertRaises(ValueError):
            validate(dict(seed=1),rows)

    def test_matching_draws_and_signs(self):
        t = np.arange(80)/HZ
        positions = np.column_stack([t*60,t*0,t*0+100])
        direction = np.tile([0.,1.,0.],(len(t),1))
        draw = t,t,positions,positions-12.,direction,direction[:,::-1],positions*0.,t<0
        nominal,_ = intervention(draw,'noisy',1)
        for sign in [1,-1]:
            feed,expected = intervention(draw,'radial150',sign)
            self.assertEqual(expected,150*sign)
            delta = np.array(feed.points['A'])-nominal.points['A']
            np.testing.assert_allclose(delta,direction*((t>=7)*expected)[:,None],atol=1e-5)
