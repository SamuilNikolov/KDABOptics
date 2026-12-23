import unittest

import numpy as np

from .angle_controls import validate
from .angle_floor import ANGLES,decisions
from .joint_change import run


def example():
    t = np.arange(125)*.2
    rays = np.tile([0.,1.,0.],(len(t),1))
    points = rays[None,:,:]*np.array([1000.,7000.])[:,None,None]
    points[0,80:,0] += 25.
    points[1,:,0] += 32.
    return t,rays,points


class AngleTests(unittest.TestCase):
    def test_level_is_range_dependent_and_jumps_unchanged(self):
        args = example()
        obs,out = decisions(*args)
        _,baseline = run(*args)
        self.assertTrue(np.array_equal(out['joint5']['active'],baseline['joint5']))
        self.assertTrue(baseline['floor'][1,-1])
        self.assertFalse(out['angle60']['active'][1,-1])
        self.assertTrue(np.any(obs['origin']['joint5'][0]>=0))
        for name in ANGLES:
            self.assertTrue(np.all(out[name]['active'][obs['origin']['joint5']>=0]))
        for a,b in zip(tuple(ANGLES),tuple(ANGLES)[1:]):
            self.assertFalse(np.any(out[b]['active']&~out[a]['active']))

    def test_future_invariance(self):
        t,r,p = example()
        _,out = decisions(t,r,p)
        for n in (7,79,83,85,94):
            _,prefix = decisions(t[:n],r[:n],p[:,:n])
            for k in ANGLES:
                np.testing.assert_array_equal(prefix[k]['active'],out[k]['active'][:,:n])

    def test_bad_start_count(self):
        obj = dict(packets=[3000,0,0],eligible=[2995,0,0],methods={m:dict(
            active=[1,0,0],level=[1,0,0],jump=[0,0,0],both=[0,0,0]) for m in ANGLES})
        s = dict(actor='DA42',mode='steady')
        validate(s,obj)
        obj['methods']['angle30']['jump'][0] += 1
        with self.assertRaises(ValueError):
            validate(s,obj)
