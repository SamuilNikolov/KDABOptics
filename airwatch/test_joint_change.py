import unittest

import numpy as np

from .gap_evidence import Packet
from .joint_change import POLICIES, fit, run
from .joint_observer import Observer
from .step_evidence import StepHistory
from .test_dose_grid import inputs


def packet(t,ray,point,epoch=1):
    obs = dict(eye_enu=np.zeros(3),ray_enu=ray,track=1) if ray is not None else None
    return Packet(t,t+.02,point,0,obs,epoch)


class ChangeTests(unittest.TestCase):
    def test_independent_jump_fit(self):
        t,r,p = inputs()
        v = fit(t,r,p)
        for j,points in enumerate(p):
            engine = StepHistory(5)
            for i,(s,ray,a) in enumerate(zip(t,r,points,strict=True)):
                row = engine.step(s,a,packet(s,ray,a).observation)
                if not row:
                    self.assertLess(i,8)
                    continue
                k = j,i-8
                np.testing.assert_allclose(row['enu_m'],v['enu'][k],atol=1.e-9)
                self.assertAlmostEqual(row['scatter'],v['scatter'][k],places=9)
                self.assertAlmostEqual(row['time_score'],v['guarded'][k],places=9)
                self.assertAlmostEqual(row['visual']['score'],v['strength'][k],places=9)
                self.assertEqual(v['agreement'][k],row['visual']['vector_difference_m']
                                 <=max(3.*row['noise_m'],.35*row['magnitude_m']))

    def test_stream_and_batched_decisions(self):
        t,r,p = inputs(171)
        p[0,55:105,2] += 33.
        obs,flags = run(t,r,p)
        for j,points in enumerate(p):
            observer = Observer()
            for i,(s,ray,a) in enumerate(zip(t,r,points,strict=True)):
                row,votes = observer.push(packet(s,ray,a))
                if row:
                    self.assertAlmostEqual(row['slow_radius'],obs['slow_radius'][j,i],places=8)
                    self.assertEqual(row['onsets'],{m:t[v[j,i]] for m,v in obs['origin'].items()
                                                   if v[j,i]>=0})
                self.assertEqual(votes,{m:flags[m][j,i] for m in POLICIES})
        for k in POLICIES[2:]:
            self.assertTrue((flags[k]>=flags['floor']).all())
        self.assertTrue((flags['joint_soft']&~flags['floor']).any())
        self.assertTrue((flags['joint5']<=flags['joint4']).all())

    def test_new_epoch_misses_and_no_retroactive_change(self):
        t,r,p = inputs()
        a = Observer()
        for i in range(33):
            row,_ = a.push(packet(t[i],r[i],p[0,i]))
        self.assertIn('change',row)
        for j in (33,40):
            row,signals = a.push(packet(t[j],r[j] if j==33 else None,p[0,j],2))
            self.assertIsNone(row)
            self.assertFalse(any(signals.values()))
            self.assertFalse(a.jumps)
            for i in range(j+1,j+7):
                row,signals = a.push(packet(t[i],r[i],p[0,i],2))
                if i<j+6 or j==40:
                    self.assertFalse(any(signals.values()))
                if row:
                    self.assertNotIn('change',row)
                    self.assertTrue(all(signals[k]==signals['floor'] for k in POLICIES[2:]))
        _,all_rows = run(t,r,p)
        for n in (6,8,9,22,33,39,87):
            _,partial = run(t[:n],r[:n],p[:1,:n])
            for m in POLICIES:
                np.testing.assert_array_equal(all_rows[m][0,:n],partial[m][0])
