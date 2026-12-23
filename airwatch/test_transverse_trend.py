import json
import unittest

import numpy as np

from .gap_evidence import Packet
from .test_rate_stream import inputs
from .trend_stream import ArrivalQueue, stream
from .transverse_trend import Trend, interval, slope_fit, timing


class TrendTests(unittest.TestCase):
    def test_arrival_warmup_and_end(self):
        rows = list(stream(inputs(),ArrivalQueue(),'A',duration=6.))
        self.assertEqual(len(rows),50)
        ready = [r for r in rows if r['status']=='estimated']
        self.assertEqual([r['t'] for r in ready],[i/5 for i in range(34,45)])
        self.assertEqual(rows[-1]['status'],'end_of_recording')
        for r in ready:
            self.assertFalse(any(q['excludes_zero'] for q in r['intervals'].values()))
            self.assertGreaterEqual(r['decision_s']+1.e-7,r['t']+1.25)
        json.dumps(rows,allow_nan=False)

    def test_timing_step_and_variable(self):
        parts = np.array([[2.,0.],[-2.,0.],[2.,0.],[-2.,0.]])
        stats = timing(np.array([2.,1.]),parts,.25)
        self.assertAlmostEqual(stats['common']['required_mps'], np.sqrt(5))
        self.assertAlmostEqual(stats['step']['required_mps'], np.sqrt(2))
        self.assertAlmostEqual(stats['variable']['required_mps'], 1.)
        rng = np.random.default_rng(41)
        parts = rng.normal(size=(50,2))
        for split in range(51):
            delta = parts.T@np.where(np.arange(50)<split, .24, -.22)
            a = timing(delta,parts,.25)
            self.assertLess(a['step']['required_mps'],1.e-10)
            self.assertLess(a['variable']['required_mps'],1.e-10)

    def test_known_ramp_and_shared_bias(self):
        t = np.arange(41)/5
        b = np.tile([[1.,0.,0.],[0.,0.,1.]],(len(t),1,1))
        depth = np.full(len(t), 800.)
        y = np.array([12.,-2.])+t[:,None]*[2.,-1.]
        fit = slope_fit(t,b,y,depth,rho=0.,random_deg=0.,fixed_deg=1.)
        np.testing.assert_allclose(fit['rate_mps'],[2.,-1.])
        self.assertAlmostEqual(fit['scale_mps'], 3./np.linalg.norm(t-t.mean()))
        self.assertTrue(interval(fit)['excludes_zero'])
        self.assertLessEqual(interval(fit)['lower_norm_mps'],np.sqrt(5))
        json.dumps(fit,allow_nan=False)

    def test_projected_correlation(self):
        t = np.linspace(0.,6.,31)
        right = np.column_stack((np.cos(t/4),np.sin(t/4),np.zeros_like(t)))
        b = np.stack((right,np.tile([0.,0.,1.],(len(t),1))),axis=1)
        fit = slope_fit(t,b,np.zeros((len(t),2)),np.full(len(t),900.),random_deg=0.,fixed_deg=0.)
        w = (t-t.mean())/np.sum((t-t.mean())**2)
        cov = np.zeros((2,2))
        for i in range(len(t)):
            for j in range(len(t)):
                cov += w[i]*w[j]*9.*.9**abs(i-j)*(b[i]@b[j].T)
        self.assertAlmostEqual(fit['scale_mps']**2,np.linalg.eigvalsh(cov)[-1])
        self.assertFalse(interval(fit)['excludes_zero'])

    def test_strict_history_and_epoch(self):
        trend = Trend(duration=4.)
        def packet(i,epoch=1,valid=True):
            t = i/5.
            observation = dict(eye_enu=[0.,0.,0.],track=5,ray_enu=[0.,1.,0.]) if valid else None
            return Packet(t,t+.02,[t*2.,800.,0.],i,observation,epoch)
        for i in range(20):
            self.assertIsNone(trend.push(packet(i)))
        row = trend.push(packet(20))
        self.assertEqual(row['decision_s'],4.02)
        np.testing.assert_allclose(row['rate_mps'],[2.,0.])
        self.assertIsNone(trend.push(packet(21,epoch=2)))
        self.assertEqual(len(trend.q),1)
        self.assertIsNone(trend.push(packet(22,valid=False)))
        self.assertFalse(trend.q)
        with self.assertRaises(ValueError):
            trend.push(packet(22))
        with self.assertRaises(ValueError):
            Trend(duration=3,hz=1)
