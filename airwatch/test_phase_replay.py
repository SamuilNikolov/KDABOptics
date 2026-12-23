from dataclasses import replace
import unittest

import numpy as np

from flight import Fleet
from .phase_inputs import CASES,CONDITIONS,PHASES,displacement,onset,scenario
from .phase_replay import block,detect,packets,score


class PhaseReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = Fleet()
        cls.scene = scenario(cls.f,'DA42','crosswind',5,0,'matched')

    def test_same_location_and_coupled_sensor_noise(self):
        s = self.scene
        for condition in CONDITIONS:
            arm = scenario(self.f,'DA42','crosswind',5,0,condition)
            self.assertEqual(arm.reference,s.reference)
            np.testing.assert_array_equal(arm.points,s.points)
            if condition!='rough_bearing':
                np.testing.assert_array_equal(arm.observed,s.observed)
            else:
                np.testing.assert_array_equal(arm.noise,s.noise)
                self.assertFalse(np.array_equal(arm.observed,s.observed))
            if condition=='larger_noise':
                np.testing.assert_allclose(arm.noise,s.noise*2)
        self.assertTrue(np.all((s.exposure>=s.t)&(s.exposure-s.t<=1/30.)))
        np.testing.assert_allclose(np.linalg.norm(s.observed,axis=1),1.)

    def test_interior_stations_and_splits(self):
        for actor in self.f.tracks:
            info = self.f.info[actor]
            for label in PHASES:
                t = onset(self.f,actor,label,0,'development')
                self.assertGreater(t,info['events'][label])
                self.assertLess(t,min([v for v in info['events'].values() if v>info['events'][label]]
                                       +[info['period']]))
        self.assertGreater(abs(self.scene.reference['bank_deg']),10.)
        with self.assertRaises(ValueError):
            onset(self.f,'DA42','crosswind',0,'unregistered')

    def test_no_truth_channel_or_prechange_shifts(self):
        s = self.scene
        for case in CASES:
            delta = displacement(s,case,1)
            self.assertFalse(delta[s.t<0].any())
            if case!='delay':
                np.testing.assert_array_equal(delta,-displacement(s,case,-1))
        x = displacement(s,'side25',-1)
        for a,b in zip(packets(s,x),packets(s,-x),strict=True):
            np.testing.assert_array_equal(a.observation['ray_enu'],b.observation['ray_enu'])
            self.assertEqual(set(a.observation),{'track','eye_enu','ray_enu'})
        alt = replace(s,reference={'hidden':True},ray=s.ray*0.)
        for a,b in zip(packets(s,x),packets(alt,x),strict=True):
            np.testing.assert_array_equal(a.point,b.point)

    def test_along_ray_step_is_not_transverse_evidence(self):
        s = self.scene
        # Exact synchronized optical rays and reports isolate the geometry.
        exact = replace(s,noise=np.zeros_like(s.noise),observed=s.ray,exposure=s.t)
        rows = {r['case']:r for r in block(exact,5,1,('radial150','side25','noisy'))}
        radial = rows['radial150']
        self.assertTrue(radial['adaptive_aligned'])
        self.assertAlmostEqual(radial['transverse_m'],0.)
        self.assertFalse(radial['adaptive_support'])
        self.assertIsNone(radial['scaled_s'])
        self.assertIsNone(radial['optical_s'])
        self.assertLess(radial['late_plane_error_m'],1.e-6)
        self.assertTrue(rows['side25']['adaptive_support'])
        self.assertIsNotNone(rows['side25']['scaled_s'])
        self.assertIsNone(rows['noisy']['step_s'])

    def test_scaled_decisions_only_remove_candidates(self):
        s = scenario(self.f,'DA42','crosswind',5,0,'larger_noise')
        for case in ('noisy','side25','up10'):
            delta = displacement(s,case,1)
            peaks,measurements = detect(packets(s,delta),5)
            self.assertTrue(all(not e['adaptive'] or e['time_guarded'] for e in peaks))
            self.assertTrue(all(not m['scaled'] or m['alert'] for m in measurements))
            row = score(s,delta,peaks,measurements)
            if case=='side25':
                self.assertTrue(row['adaptive_aligned'])
                self.assertIsNotNone(row['adaptive_scale'])

    def test_persistent_preexisting_alarm_gets_no_onset_credit(self):
        s = self.scene
        d = displacement(s,'noisy',1)
        rows = [dict(decision_s=t,alert=True,scaled=True) for t in (-1.,0.,.5)]
        result = score(s,d,[],rows)
        self.assertTrue(result['early_optical'])
        self.assertIsNone(result['optical_s'])
        self.assertIsNone(result['scaled_s'])
        self.assertIsNone(result['late_plane_error_m'])
