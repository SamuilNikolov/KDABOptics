from pathlib import Path
import unittest

import numpy as np
from sitegeo import llh
from .epoch_shift import EpochStream,fit,candidate,abrupt,normalize_report
from .epoch_trials import conditions,decisions,draw
from .test_freshness import report


class EpochTests(unittest.TestCase):
    def model(self,delta,shift=0.,bias=0.):
        t = np.arange(10.)+shift
        p = np.zeros((10,3))
        p[:,0] = 45.*t+bias
        p[5:,0] += delta
        v = np.zeros_like(p)
        v[:,0] = 45.
        return fit(t,p,v)

    def test_signed_step_invariant_to_phase_and_position_origin(self):
        for change in (25.,-25.):
            a = self.model(change)
            b = self.model(change,1700000000.,-1000.)
            self.assertAlmostEqual(a['estimate_m'],change)
            self.assertAlmostEqual(a['z'],b['z'])
            self.assertEqual(a['first_after_s'],5.)
            self.assertTrue(abrupt(a))
        self.assertFalse(candidate(self.model(0.)))

    def test_clock_alias_is_not_certified(self):
        packets = [report(i,40*i-(24 if i>=6 else 0),position_t=i,velocity_enu_mps=[40.,0.,0.])
                   for i in range(1,11)]
        result = list(EpochStream('A').run(packets))
        self.assertTrue(any(r['abrupt_step'] for r in result))
        self.assertEqual(result[-1]['interpretation'],'clock_ambiguous')
        self.assertAlmostEqual(result[-1]['change']['equivalent_lag_change_s'],.6)
        self.assertFalse(any(r['camera_support'] for r in result))

    def test_ramp_prefers_velocity_explanation(self):
        t = np.arange(12.)
        a = np.ones((12,3))*[40.,0.,0.]
        points = a*t[:,None]
        points[5:,0] += np.arange(1,8)*7.
        m = fit(t,points,a)
        self.assertGreater(m['ramp_z'],abs(m['z']))
        self.assertFalse(abrupt(m))

    def test_position_age_must_be_explicit(self):
        self.assertFalse(normalize_report(dict(t=5.,seen=.01))['position_valid'])
        self.assertFalse(normalize_report(dict(t=5.,seen_pos=4.))['position_valid'])
        self.assertEqual(normalize_report(dict(t=5.,seen_pos=.4))['position_t'],4.6)
        for r in (dict(seen_pos=.4,position_t=3.),dict(seen_pos=-.1),dict(seen_pos=float('nan'))):
            with self.assertRaises(ValueError):
                normalize_report(dict(t=5.,**r))

    def test_duplicates_and_velocity_gap(self):
        events = [report(t,40*t,position_t=t,velocity_enu_mps=[40.,0.,0.],
                         velocity_t=t if t!=6 else t-1.) for t in range(1,9)]
        events.insert(4,report(4.5,160,seen_pos=.5,velocity_enu_mps=[40.,0.,0.]))
        s = EpochStream('A')
        r = list(s.run(events))
        self.assertEqual(s.counts['old_or_repeat'],1)
        self.assertIsNotNone(r[4]['change'])
        self.assertIsNone(r[5]['change'])
        self.assertIsNone(r[-1]['change'])

    def test_stream_matches_accelerated_replay(self):
        scene = draw('cross_40_750',451,Path('.'),None)
        for p,_,packets,repeats in conditions(scene,'cross_40_750',451):
            if p not in ('cache','async','hidden'):
                continue
            expected = decisions(scene,packets,repeats)[25]
            events = [dict(kind='frame',arrival_s=t,data=f) for t,f in scene[5]]
            for i,(f,states) in packets.items():
                stamp = float(scene[7][i])
                lon,lat,h = llh(states[25]).tolist()
                data = dict(t=stamp,id='A',seen_pos=stamp-f.t,lon=lon,lat=lat,h=h,velocity_enu_mps=list(f.speed))
                events.append(dict(kind='report',arrival_s=f.arrival,data=data))
                if repeats[i]:
                    events.append(dict(kind='report',arrival_s=f.arrival+.85,data=data))
                events.append(dict(kind='tick',arrival_s=f.due))
            events.sort(key=lambda e:(e['arrival_s'],e['kind']=='tick'))
            actual = list(EpochStream('A').run(events))
            self.assertEqual(len(actual),len(expected))
            for row,(_,_,other) in zip(actual,expected):
                self.assertEqual(row['interpretation'],other['interpretation'])
                self.assertEqual(row['camera_support'],other['camera_support'])
                if row['change']:
                    self.assertAlmostEqual(row['change']['estimate_m'],other['change']['estimate_m'],places=4)
