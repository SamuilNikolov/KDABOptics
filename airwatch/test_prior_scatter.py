import unittest
import numpy as np

from .gap_evidence import Packet
from .prior_scatter import PriorScatter,adjusted,roughness,MEDIAN3


class PriorTests(unittest.TestCase):
    def test_covariance_and_motion_cancellation(self):
        t = np.array([0.,.18,.43])
        w = np.array([.25/.43,-1.,.18/.43])
        variance = float(w@(.9**(abs(t[:,None]-t)/.2))@w)
        packets = [Packet(s,s,[10+s*10,40.-s,7.+s]) for s in t]
        self.assertAlmostEqual(roughness(*packets),0.)
        packets[1].point[0] += 2.
        self.assertAlmostEqual(roughness(*packets),2./(3*variance**.5*MEDIAN3))
        with self.assertRaises(ValueError):
            roughness(*reversed(packets))

    def test_neither_peak_nor_neighbor_data_enter_prior(self):
        for hz in (1,2,5,10):
            a,b = PriorScatter(hz),PriorScatter(hz)
            n = 200+a.lag
            rng = np.random.default_rng(hz)
            for i in range(n):
                x = rng.normal(size=3)
                clean = a.push(Packet(i/hz,i/hz,x))
                altered = b.push(Packet(i/hz,i/hz,x*100 if i>=200 else x))
            self.assertIsNotNone(clean)
            self.assertEqual(clean,altered)
            self.assertIsNone(a.push(Packet(n/hz,n/hz,None)))
            self.assertIsNone(b.push(Packet((n+4)/hz,(n+4)/hz,x)))

    def test_floor_only_and_no_double_counting(self):
        event = dict(scatter=2.,time_score=6.)
        self.assertEqual(adjusted(event,None),6.)
        self.assertEqual(adjusted(event,1.8),6.)
        self.assertEqual(adjusted(event,3.),4.)
        with self.assertRaises(ValueError):
            adjusted(event,.8)

    def test_recovery_of_known_noise_scale(self):
        engine = PriorScatter(5)
        rng = np.random.default_rng(39)
        xyz = np.zeros(3)
        scales = []
        for i in range(3000):
            xyz = .9*xyz+6.*np.sqrt(1.-.9**2)*rng.normal(size=3)
            scale = engine.push(Packet(i/5,i/5,xyz+[i*3.,0.,0.]))
            if scale is not None:
                scales.append(scale)
        self.assertAlmostEqual(np.median(scales),2.,delta=.1)
