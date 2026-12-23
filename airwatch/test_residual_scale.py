import math
import unittest

import numpy as np

from .gap_evidence import Packet
from .residual_scale import ratio,ResidualScale


def sample(i,x):
    return i/5,np.array([[1.,0.,0.],[0.,0.,1.]]),[x,0.],1000.


def packet(i,x,epoch=1):
    obs = dict(track=1,eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.])
    return Packet(i/5,i/5,np.array([x,1000.,0.]),i,obs,epoch)


class ScaleTests(unittest.TestCase):
    def test_unrelated_noise_and_constant_bias(self):
        values = [sample(i,7. if i<3 else 10.) for i in range(6)]
        expected = 9./math.sqrt(2.*math.log(2.)*6.*9.)
        self.assertAlmostEqual(ratio(values,3,rho=0.,angular_deg=0.),expected)
        self.assertEqual(ratio([sample(i,7.) for i in range(6)],3),0.)
        with self.assertRaises(ValueError):
            ratio(values[::-1],3)

    def test_excludes_detection_window(self):
        a,b = ResidualScale(5),ResidualScale(5)
        for i in range(100):
            first = a.push(packet(i,0.))
            second = b.push(packet(i,100. if i>=89 else 0.))
            self.assertEqual(first,second)
        self.assertEqual(first,1.)
        self.assertEqual(a.history[-1][0],88/5)
        self.assertTrue(all(s[0]<99/5-2. for s in b.history))

    def test_noise_and_breaks(self):
        for why in ('gap','epoch','invalid'):
            model = ResidualScale(5)
            for i in range(100):
                result = model.push(packet(i,100.*math.sin(i*.3)))
            self.assertEqual(result,4.)
            bad = dict(gap=packet(103,1.),epoch=packet(100,0.,epoch=2),
                       invalid=Packet(20.,20.,None))[why]
            self.assertIsNone(model.push(bad))
            self.assertFalse(model.scales)
            with self.assertRaises(ValueError):
                model.push(bad)
