import unittest

import numpy as np

from flight import Fleet,sample
from .circuit_controls import controls,evaluate,limits,phase,WARMUP
from .gap_evidence import Packet


class CircuitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = Fleet()
        cls.actor = 'C172P'
        cls.info = cls.f.info[cls.actor]
        cls.n = cls.info['period']

    def series(self,condition):
        return list(controls(self.f,self.actor,1,0,condition))

    def test_paired_noise_loss_and_invalid_fixes(self):
        valid = self.series('matched')
        self.assertEqual(len(valid),self.n+WARMUP)
        ref = {p.stamp:p.point for p in valid}
        lost = self.series('missing')
        self.assertLess(len(lost),len(valid))
        np.testing.assert_array_equal([p.point for p in lost],[ref[p.stamp] for p in lost])
        invalid = self.series('invalid_fix')
        self.assertEqual([p.stamp for p in valid],[p.stamp for p in invalid])
        self.assertEqual(sum(p.point is None for p in invalid),4*self.n//60)
        for p in invalid:
            self.assertEqual(p.point is None,30<=p.stamp%60<34)

    def test_only_declared_shift_or_scale_changes(self):
        base,clock,larger = [self.series(c) for c in ('matched','clock_step','larger_noise')]
        t = np.array([p.stamp for p in base])
        path = self.f.tracks[self.actor]
        exact = sample(path,t)[:,:3]
        lagged = sample(path,t-.2*((t%60)>=30))[:,:3]
        noise = np.array([p.point for p in base])-exact
        np.testing.assert_allclose([p.point for p in clock],lagged+noise,atol=1.e-9)
        np.testing.assert_allclose([p.point for p in larger],exact+noise*2,atol=1.e-9)
        with self.assertRaises(ValueError):
            self.series('unregistered')

    def test_phase_and_horizon(self):
        for k,u in self.info['events'].items():
            self.assertEqual(phase(self.info,u),k)
        self.assertEqual(phase(self.info,-.2),'exit')
        self.assertEqual(phase(self.info,self.n),'lineup')
        # One peak inside the scored horizon. The others are warm-up and post-run.
        packets = [Packet(i,i,[30.*sum(i>=t for t in (-6,8,26)),500.+2*i,0.])
                   for i in range(-12,35)]
        results = evaluate(packets,dict(self.info,period=20),1)
        self.assertEqual(len(results),2*len(limits(1)))
        for r in results:
            self.assertEqual((r['seconds'],r['tested'],r['valid']),(20,20,20))
            self.assertEqual(r['alarms'],1)
            self.assertEqual(r['phases'],{'lineup':1})
            self.assertEqual(r['examples'][0]['onset_s'],8)

    def test_single_invalid_fix_resets_at_all_budgets(self):
        data = [Packet(i,i,None if i==7 else [25.*(i>=8),500.+2*i,0.]) for i in range(-12,20)]
        for r in evaluate(data,dict(self.info,period=20),1):
            self.assertEqual(r['invalid'],1)
            self.assertLess(r['tested'],r['valid'])
            self.assertEqual(r['alarms'],0)
