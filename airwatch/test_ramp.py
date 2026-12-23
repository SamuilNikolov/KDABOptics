import unittest
from copy import deepcopy

import numpy as np

from flight import Fleet
from .gap_evidence import Packet
from .phase_inputs import EYE
from .ramp_inputs import generate, intervention
from .ramp_monitor import Monitor
from .ramp_report import paired, position_summary, trend_summary
from .ramp_trial import measure
from .transverse_trend import Trend


class RampTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fleet = Fleet()
        cls.spec = dict(actor='DA42',phase='liftoff',seed=1,condition='matched')
        cls.scene = generate(cls.fleet,**cls.spec)

    def test_common_measurement_and_separate_spatial_target(self):
        scene = self.scene
        base,zero = intervention(scene,'noisy',1)
        later,unchanged = intervention(scene,'delay',1)
        a,d = intervention(scene,'side1_delay',1)
        b,e = intervention(scene,'side1',1)
        np.testing.assert_array_equal(zero,unchanged)
        np.testing.assert_array_equal(d,e)
        np.testing.assert_allclose(a-later,b-base,atol=1.e-10)
        np.testing.assert_array_equal(a[scene.stamps<0],base[scene.stamps<0])
        np.testing.assert_allclose(np.linalg.norm(d,axis=1),np.maximum(0.,scene.stamps))
        np.testing.assert_allclose(np.sum(scene.ray*d,axis=1),0.,atol=1.e-12)

    def test_causal_parity_and_reset(self):
        scene = self.scene
        data = intervention(scene,'side2',-1)[0]
        detector = Monitor()
        baseline = Trend(duration=8)
        n = 0
        for i in range(66):
            p = Packet(scene.stamps[i],scene.available[i],data[i],i,
                       dict(track=1,eye_enu=EYE,ray_enu=scene.measurements[i]),1)
            old = baseline.push(p)
            r = detector.push(p)
            if r and 8 in r['trends']:
                new = r['trends'][8]['fit']
                self.assertEqual(new['samples'],old['samples'])
                self.assertEqual(new['timing'],old['timing'])
                n += 1
        self.assertEqual(n,5)
        self.assertIsNone(detector.push(Packet(scene.stamps[66],scene.available[66],None)))
        self.assertFalse(detector.history)
        self.assertFalse(detector.streak)

    def test_clock_control_and_no_credit_on_early_hit(self):
        block = measure(self.fleet,self.spec,('noisy','delay','side1_delay'))
        # Construct a matched position hit while only the delay control fires.
        obj = deepcopy(block['results']['side1_delay']['positions'][0])
        self.assertIsNotNone(obj['first'])
        block['results']['delay']['positions'][0] = obj
        x,y = paired([(self.spec,block)])
        a = next(r for r in position_summary(x) if r['scope']=='all'
                 and r['method']=='nominal' and r['case']=='side1_delay')
        self.assertEqual(a['raw'],1)
        self.assertEqual(a['paired'],0)
        control = next(r for r in position_summary(x) if r['scope']=='all'
                       and r['method']=='nominal' and r['case']=='delay')
        self.assertEqual(control['quiet'],0)
        self.assertEqual(a['quiet'],control['quiet'])
        self.assertIsNone(a['time_s_p50'])
        for r in trend_summary(y):
            if r['case'] in ('delay','side1_delay') and r['method']=='nominal':
                self.assertEqual(r['common_quiet'],0)
            if r['case']=='delay':
                self.assertEqual(r['paired'],0)
