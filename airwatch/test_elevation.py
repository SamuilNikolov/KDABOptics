import json
import unittest

import numpy as np

from .elevation import estimate, at_cap
from .elevation_stream import ArrivalQueue, stream
from .test_rate_stream import inputs


class ElevationTests(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(31)/5
        self.p = np.tile([800., 600., 200.], (31, 1))
        self.r = self.p/np.linalg.norm(self.p, axis=1)[:, None]
        self.v = np.zeros_like(self.r)

    def run_fit(self, offset, **settings):
        return estimate(self.t, self.r, self.v, self.p+offset, **settings)

    def test_horizontal_adversary_attains_bound(self):
        for sign in (-1., 1.):
            a = self.run_fit(sign*np.array([40., 30., 0.]), sigma=.001,
                             random_deg=0., fixed_deg=0.)
            self.assertAlmostEqual(a['sensitivity'], .2)
            self.assertAlmostEqual(a['estimate_m'], -10.*sign)
            self.assertTrue(49.9 < a['critical_m'] < 50.)
            self.assertEqual(at_cap(a, 25.)['sign'], -sign)
            self.assertEqual(at_cap(a, 50.)['sign'], 0)

    def test_level_track_and_radial_shift(self):
        self.assertAlmostEqual(self.run_fit(150.*self.r)['estimate_m'], 0.)
        self.r[:, :] = [.8, .6, 0.]
        self.p[:, 2] = 0.
        a = self.run_fit([500., 200., 50.])
        self.assertIsNone(a['critical_m'])
        self.assertEqual(at_cap(a, 10000.)['sign'], 1)
        self.assertEqual(self.run_fit(0.)['critical_m'], 0.)
        json.dumps(a, allow_nan=False)

    def test_changing_bearing_and_uncertain_time(self):
        self.p[:, 0] += self.t*30
        self.r = self.p/np.linalg.norm(self.p, axis=1)[:, None]
        self.v = np.gradient(self.r, self.t, axis=0)
        delta = np.column_stack((35*np.sin(self.t), 35*np.cos(self.t), np.full(31, 10.)))
        a = self.run_fit(delta)
        self.assertGreater(a['clock_m'], 0.)
        self.assertLessEqual(abs(a['estimate_m']-10.), a['sensitivity']*35.)
        self.assertTrue(0. <= a['mean_time_s'] <= 6.)
        self.assertLessEqual(at_cap(a, 35.)['low_m'], 10.)
        self.assertGreaterEqual(at_cap(a, 35.)['high_m'], 10.)

    def test_geometry_and_bad_input(self):
        self.assertEqual(estimate(self.t[:3], self.r[:3], self.v[:3], self.p[:3])['status'], 'warmup')
        self.assertEqual(self.run_fit(-2*self.p)['status'], 'outside_geometry')
        self.r[:] = [0., 0., 1.]
        self.assertEqual(self.run_fit(0.)['status'], 'outside_geometry')
        with self.assertRaises(ValueError):
            at_cap({}, -1)
        for args in (dict(sigma=0), dict(bound=np.nan), dict(rho=1.), dict(design_m=-1)):
            with self.assertRaises(ValueError):
                self.run_fit(0., **args)
        self.t[1] = self.t[0]
        with self.assertRaises(ValueError):
            self.run_fit(0.)

    def test_causal_stream(self):
        rows = list(stream(inputs(), ArrivalQueue(), 'A'))
        self.assertEqual(len(rows), 50)
        self.assertEqual([r['t'] for r in rows if 'conditional' in r], [i/5 for i in range(34,45)])
        for r in rows:
            if 'conditional' in r:
                self.assertGreaterEqual(r['decision_s']+1.e-7, r['t']+1.25)
                self.assertTrue(all(c['sign']==0 for c in r['conditional']))
        with self.assertRaises(ValueError):
            list(stream([], ArrivalQueue(), 'A', caps=[50, 25]))
        json.dumps(rows, allow_nan=False)
