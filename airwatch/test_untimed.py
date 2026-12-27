import json
import unittest

import numpy as np

from . import untimed_floor as f
from .test_anchor import empty
from .test_rebound import track


class UntimedTests(unittest.TestCase):
    def test_profile_direction_and_recovery(self):
        p = f.study.profiles(np.arange(-1.,6.))
        self.assertEqual(tuple(p),f.study.CASES)
        np.testing.assert_equal(p['late']+p['recover'],1.)
        np.testing.assert_equal(p['brief'],[0.,1.,1.,1.,0.,0.,0.])
        np.testing.assert_equal(p['repeat'],[0.,1.,1.,0.,1.,1.,0.])
        np.testing.assert_equal(p['ramp'],[0.,0.,.25,.5,.75,1.,1.])

    def test_velocity_channel_and_noise_preservation(self):
        def trajectory(t):
            return np.c_[40.*t+t**2,0.*t,0.*t]
        t = np.arange(12.)
        v = np.c_[40.+2*t,0.*t,0.*t]
        base = dict(point=trajectory(t)+.5,velocity=v-.5)
        extra = np.full(12,.9)
        for separate in (False,True):
            test = f.study.perturb(trajectory,base,t,extra,.45,separate)
            np.testing.assert_allclose(test['point'],trajectory(t-.9)+.5)
            np.testing.assert_allclose(test['velocity'][:,0],v[:,0]-.05-(0. if separate else 1.8))
            np.testing.assert_allclose(test['axis'][:,0],1.)
        np.testing.assert_equal(base['velocity'],v-.5)

    def test_bracket_subtracts_before_calibration(self):
        rows = track(100.,.25)
        q = f.summarize(rows,empty(12),np.array([12]))
        self.assertEqual(q['features'].shape,(12,54))
        limit = f.lower(q['bracket'],0.)
        np.testing.assert_allclose(limit[4:],52.)
        np.testing.assert_equal(limit[:4],0.)
        rows = track(-35.,.25)
        q = f.summarize(rows,empty(12),np.array([12]))
        np.testing.assert_equal(f.lower(q['bracket'],0.),0.)

    def test_limits_agree_at_every_prefix(self):
        spec = f.validate(json.loads(f.MODEL.read_text()))
        rows = track(-105.,.25)
        def calculate(r):
            q = f.summarize(r,empty(len(r)),np.array([len(r)]))
            return {k:d for k,d,_ in f.limits(q,spec,0)}
        full = calculate(rows)
        for i in range(1,12):
            sample = rows[:i].copy()
            sample[:,[2,9]] -= 5000.
            for k,d in calculate(sample).items():
                np.testing.assert_allclose(d,full[k][:i],atol=1.e-7)
        spec['weights']['point']['sd'][0] = 0.
        with self.assertRaises(ValueError):
            f.validate(spec)
