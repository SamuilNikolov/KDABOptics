import math
import unittest

import numpy as np

from .displacement import Offset
from .gap_evidence import Packet
from .geometry import unit
from .transverse_region import Envelope,region,required


class RegionTests(unittest.TestCase):
    def test_exact_norm_and_axis_extrema(self):
        r = region([10.,-4.],[20.,0.],.25,1.,2.)
        self.assertEqual(r['component_low_m'],[3.,-6.])
        self.assertEqual(r['component_high_m'],[17.,-2.])
        self.assertAlmostEqual(r['lower_m'],math.hypot(5,4)-2.)
        self.assertAlmostEqual(r['upper_m'],math.hypot(15,4)+2.)
        self.assertEqual(required(r,[5,-2]),2.)
        # A corner of the enclosing axis-aligned box is outside the capsule.
        self.assertGreater(required(r,[3,-6]),2.)
        self.assertEqual(required(r,[11,-4]),0.)
        with self.assertRaises(ValueError):
            required(r,5.)

    def test_zero_or_unresolved_motion(self):
        for speed in [0.,1.e-8]:
            r = region([0.,0.],[speed,0.],.25,2.,3.)
            self.assertEqual(r['lower_m'],0.)
            self.assertAlmostEqual(r['upper_m'],6.)
            self.assertAlmostEqual(required(r,[6.,0.]),3.-speed*.125)
        for args in [(1.,0.,1.),(-.2,2.,2.),(1.,1.,-1.)]:
            with self.assertRaises(ValueError):
                region([0.,1.],[0.,0.],*args)

    def test_matches_unscaled_offset_for_continuous_tracks(self):
        rng = np.random.default_rng(1847)
        for hz in (1,2,5,10):
            env,model = Envelope(hz),Offset(report_hz=hz)
            for i in range(40):
                t = (i+rng.uniform(-.04,.04))/hz
                p = np.array([50.*t,1200.,100.+3.*t])
                obs = dict(ray_enu=unit(p),eye_enu=[0.,0.,0.],track=1)
                point = p+[12.,15.,-7.]+rng.normal(0.,3.,3)
                d = model.step(t,obs,point,fit=False)
                row = env.push(Packet(t,t,point,i,obs,1))
                self.assertEqual(row is None,'time_score' not in d)
                if row:
                    self.assertAlmostEqual(required(row,[0.,0.]),d['time_score'])
                    self.assertAlmostEqual(row['lower_m'],max(0.,d['min_transverse_m']-row['radius_m']))
                    np.testing.assert_allclose(row['center_m'],[d['mean_right_m'],d['mean_up_m']])

    def test_resets_and_radial_blindness(self):
        for mode in ('gap','epoch','track','origin','missing'):
            env = Envelope()
            for i in range(15):
                obs = dict(ray_enu=[0.,1.,0.],eye_enu=[0.,0.,0.],track=1)
                result = env.push(Packet(i/5,i/5,np.array([0.,1400.,0.]),i,obs,1))
            self.assertEqual(result['center_m'],[0.,0.])
            if mode=='track':
                obs['track'] = 2
            if mode=='origin':
                obs['eye_enu'][1] = 1.
            t = 4. if mode=='gap' else 3.
            p = None if mode=='missing' else np.array([0.,1100.,0.])
            self.assertIsNone(env.push(Packet(t,t,p,15,obs,2 if mode=='epoch' else 1)))
