from copy import deepcopy
import unittest
from unittest.mock import patch

import numpy as np

from . import sight_trial as trial
from .sight_envelope import Monitor,RULES


class UnassignedTests(unittest.TestCase):
    def fixture(self,labels=True):
        t = np.arange(45)*.2+7.04
        frame = [dict(t=0.,observations=[])]
        for u in t:
            o = dict(eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.])
            frame.append(dict(t=u+.02,observations=[o]))
        clip = dict(optical=frame,targets=[[]]+[['A' if labels else 'B'] for _ in t],
                    actor='A',eye=[0.,0.,0.])
        pos = np.tile([0.,1200.,0.],(45,1))
        delta = np.zeros((len(trial.CASES),45,3))
        delta[trial.CASES.index('side100'),:,0] = 100.
        reports = delta+pos
        compared = trial.compare(frame,np.zeros(3),t,reports)
        with patch.object(trial,'Fleet') as f:
            f.return_value.at.return_value = {'A':pos}
            rows = trial.audit(f(),clip,[t,t,pos,pos],reports,delta,compared)
        return t,frame,reports,rows

    def test_online_equivalence_and_clock_nesting(self):
        t,frames,reports,rows = self.fixture()
        trial.validate(None,rows)
        for k in RULES:
            m = Monitor(k)
            trace = [m.push(stamp,f['t'],point,f['observations'])
                     for f,stamp,point in zip(frames[1:],t,reports[trial.CASES.index('side100')],strict=True)]
            first = next(i for i,r in enumerate(trace) if r['positive_triple'])
            self.assertEqual(first,rows[k]['side100']['first']['packet'])
            self.assertEqual(first,2)
            a = rows[k]['side100']['fixed']
            self.assertTrue(a['valid'] and a['covered'])
            np.testing.assert_allclose(trace[20]['transverse_m'],[a['low'],a['high']])
            self.assertIsNone(rows[k]['noisy']['first'])
        broken = deepcopy(rows)
        broken['wide']['side100']['fixed']['low'] = 105.
        with self.assertRaises(ValueError):
            trial.validate(None,broken)

    def test_labels_cannot_create_a_solution(self):
        r = self.fixture()[3]
        wrong = self.fixture(False)[3]
        for k in RULES:
            x = wrong[k]['side100']['first']
            self.assertEqual(r[k]['side100']['first']['low'],x['low'])
            self.assertFalse(x['present'] or x['valid'])
        trial.validate(None,wrong)
