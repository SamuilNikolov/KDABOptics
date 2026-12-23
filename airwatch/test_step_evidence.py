import json
import unittest
from dataclasses import replace

import numpy as np

from .geometry import unit
from .step_evidence import StepHistory,contrast,estimate,Sample


def example(delta=(25.,0.,12.)):
    times = [0.,.21,.41,.60,.802,1.01,1.225,1.39,1.585]
    samples = []
    for i,t in enumerate(times):
        distance = 1000.+40.*t+.7*t*t
        target = np.array([0.,distance,0.])
        o = dict(track=3,eye_enu=[0.,0.,0.],ray_enu=unit(target),visual_model='DA42',
                 metric=dict(method='frontal_span',range_m=distance+75.))
        samples.append(Sample(t,target+np.array(delta)*(i>=6),o))
    return samples


class StepTests(unittest.TestCase):
    def test_possible_time_shift(self):
        samples = example((0.,-16.,0.))
        shifted = [replace(s,point=s.point+[0.,40.*s.t,0.]) for s in samples]
        result = estimate(shifted,6)
        self.assertTrue(result['report_jump'])
        self.assertFalse(result['time_guarded'])
        self.assertAlmostEqual(result['min_step_m'],0.,places=6)
        self.assertAlmostEqual(result['implied_time_s'],-.196,places=2)
        self.assertTrue(estimate(example(),6)['time_guarded'])

    def test_irregular_gls_cancels_acceleration(self):
        samples = example()
        actual = estimate(samples,6)
        np.testing.assert_allclose(actual['enu_m'],[25.,0.,12.],atol=1e-8)
        self.assertTrue(actual['report_jump'])
        self.assertTrue(actual['transverse_supported'])
        self.assertAlmostEqual(actual['visual']['right_m'],25.)
        self.assertAlmostEqual(actual['visual']['up_m'],12.)
        self.assertEqual(actual['onset_s'],samples[6].t)
        self.assertEqual(actual['available_s'],samples[-1].t)
        json.dumps(actual,allow_nan=False)
        times = np.array([s.t for s in samples])
        for rho in (0.,.9,.999):
            w,sigma,L,_,_ = contrast(times,6,rho=rho)
            self.assertAlmostEqual(np.linalg.norm(w@L),sigma)
            np.testing.assert_allclose(w@np.vander(times,3),np.zeros(3),atol=1e-9)
            self.assertAlmostEqual(sum(w[6:]),1.)

    def test_report_control_and_false_jumps(self):
        clean = example((0.,0.,0.))
        self.assertFalse(estimate(clean,6)['report_jump'])
        clean[6] = replace(clean[6],point=clean[6].point+[150.,0.,0.])
        self.assertFalse(estimate(clean,6)['report_jump'])

    def test_along_ray_is_report_only(self):
        samples = example((0.,-150.,0.))
        result = estimate(samples,6)
        self.assertTrue(result['report_jump'])
        self.assertFalse(result['transverse_supported'])
        self.assertAlmostEqual(result['visual']['magnitude_m'],0.)
        self.assertAlmostEqual(result['visual']['span_change_m'],-150.)
        samples[1].observation['visual_model'] = 'DA62'
        self.assertNotIn('span_change_m',estimate(samples,6)['visual'])

    def test_no_borrowing_visual_identity(self):
        samples = example()
        samples[-1].observation['track'] = 4
        self.assertEqual(estimate(samples,6)['visual']['status'],'track_change')
        samples[-1] = replace(samples[-1],observation=None)
        result = estimate(samples,6)
        self.assertTrue(result['report_jump'])
        self.assertFalse(result['transverse_supported'])
        self.assertEqual(result['visual']['status'],'missing_optics')

    def test_causal_and_reset(self):
        window = StepHistory()
        samples = example()
        updates = [window.step(s.t,s.point,s.observation) for s in samples]
        self.assertTrue(all(v is None for v in updates[:-1]))
        self.assertEqual(updates[-1],estimate(samples,6))
        with self.assertRaises(ValueError):
            window.step(samples[-1].t,[0,0,0])
        self.assertIsNone(window.step(2.,[0.,1000.,5.]))
        for bad in [np.nan,np.inf]:
            with self.assertRaises(ValueError):
                window.step(2.2,[0.,1000.,bad])
