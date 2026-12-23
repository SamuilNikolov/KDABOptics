import unittest

import numpy as np

from .gap_evidence import Packet
from .range_contrast import compare,contrast
from .range_monitor import Monitor


def packets(change,visual=0.,lost=None):
    for i in range(40):
        t = i/5.
        depth = 2000.-55.*t
        point = np.array([0.,depth+(change if i>=20 else 0.),0.])
        span = depth+40.+6.*t+(visual if i>=20 else 0.)
        obs = dict(track=1,ray_enu=[0.,1.,0.],eye_enu=[0.,0.,0.],visual_model='DA62',
                   metric=dict(method='frontal_span',range_m=span))
        yield Packet(t,t,point,i,None if i==lost else obs,1)


class RangeMonitorTests(unittest.TestCase):
    def test_known_trend(self):
        h = list(packets(-100.))[15:25]
        for method in ('trend','robust'):
            r = compare(h,5,method)
            self.assertAlmostEqual(r['change_m'],-100.)
            self.assertAlmostEqual(r['scatter_m'],0.)
            self.assertAlmostEqual(r['slope_mps'],-6.)
        self.assertAlmostEqual(compare(h,5,'medians')['change_m'],-106.)
        with self.assertRaises(ValueError):
            contrast([0]*6,[1]*6,'trend')

    def test_causal_support_and_coherent_size(self):
        for visual,lost,status in [(0.,None,'consistent'),(100.,None,'weak_span_contrast'),
                                   (0.,19,'unavailable'),(-140.,None,'conflicting_size')]:
            engine = Monitor()
            rows = [r for p in packets(100.,visual,lost) for r in engine.push(p)
                    if r['method']=='trend' and r['onset_s']==4.]
            self.assertEqual([r['decision_s'] for r in rows],[4.6,4.8,5.4])
            for r in rows:
                self.assertEqual(r['status'],status)
                self.assertAlmostEqual(r['jump']['range_m'],100.)
                self.assertLessEqual(r['jump']['decision_s'],r['decision_s'])

    def test_size_jump_without_report_step(self):
        engine = Monitor()
        rows = [r for p in packets(0.,100.) for r in engine.push(p)]
        self.assertTrue(rows)
        self.assertEqual(set(r['status'] for r in rows),{'no_report_step'})
        h = list(packets(0.))[:6]
        h[3].observation['visual_model'] = 'DA42'
        self.assertEqual(compare(h,3,'trend')['status'],'unstable_type')
