from dataclasses import replace
from itertools import product
import unittest

from .freshness import Fix, Stream
from .sparse_motion import reader, along, difference, ReferenceClock
from .test_freshness import stream,report


def fixes(shift=0.,age=0.,budget=.6,speed=40.):
    return [Fix(t,t+.2,((t-(age if t>=5 else 0))*speed+(shift if t>=5 else 0),1000.,0.),
                budget,(speed,0.,0.)) for t in range(1,7)]


class SparseTests(unittest.TestCase):
    def test_constant_velocity_indistinguishable(self):
        stale = fixes(age=.5,speed=50.)
        displaced = fixes(shift=-25.,speed=50.)
        self.assertEqual(stale,displaced)
        j = along(stale)
        self.assertTrue(j['nominal_flag'])
        self.assertTrue(j['timing_compatible'])
        self.assertFalse(j['flag'])
        self.assertEqual(j['timing_interval_m'],(-55.,5.))

    def test_endpoints_match_exhaustive_integration(self):
        group = [replace(f,speed=(25.+i,3.,0.),uncertainty=.15+i*.07)
                 for i,f in enumerate(fixes(-25.))]
        samples = []
        for signs in product([0,1],repeat=len(group)):
            times = [f.t-s*f.uncertainty for f,s in zip(group,signs)]
            pos = [x.point[0] for x in group]
            integral = 0.
            for i in range(1,len(group)):
                integral += (times[i]-times[i-1])*(group[i-1].speed[0]+group[i].speed[0])*.5
                pos[i] -= integral
            samples.append(sum(pos[-2:])/2.-sum(pos[:-2])/4.)
        d,l,h = difference(group,(1.,0.,0.))
        self.assertAlmostEqual(d,samples[0])
        self.assertAlmostEqual(l,min(samples))
        self.assertAlmostEqual(h,max(samples))

    def test_tight_times_both_signs(self):
        for s in (25.,-25.):
            self.assertTrue(along(fixes(shift=s,budget=.1))['flag'])
            self.assertFalse(along(fixes(shift=s))['flag'])
            self.assertEqual(along(fixes(shift=s))['estimate_m'],s)
        self.assertIsNone(along(fixes(speed=4.)))
        self.assertIsNone(along(fixes()[:3]))
        self.assertFalse(along(fixes()[:-1]+fixes(50.)[-1:])['flag'])

    def test_no_motion_after_break_or_unchanged(self):
        for mode in ('gap','missing','repeat'):
            obs = fixes(-45.,budget=.1)
            if mode=='gap':
                del obs[1:4]
            elif mode=='missing':
                obs[3] = replace(obs[3],speed=None)
            else:
                obs[3] = replace(obs[3],point=obs[2].point)
            s = reader('A')
            for f in obs:
                r = s.monitor.push(f,s.camera,f.due)
            self.assertIsNone(r['motion'])

    def test_unchanged_optical_gate(self):
        reports = [report(t,t*30+(40 if t>=5 else 0),velocity_enu_mps=[30.,0.,0.])
                   for t in range(1,8)]
        events = stream(reports)
        old = list(Stream('A').run(events))
        new = list(reader('A').run(events))
        self.assertEqual(len(old),len(new))
        for x,y in zip(old,new):
            self.assertEqual(x,{k:y[k] for k in x})
        self.assertTrue(new[-1]['alert'])
        self.assertFalse(new[-1]['uses_depth_assumption'])
        self.assertIn('center_right_up_m',new[-1])

    def test_report_only_does_not_issue_optical_alert(self):
        s = reader('A',.05)
        packets = [report(t,30*t-(25 if t>=5 else 0),velocity_enu_mps=[30.,0.,0.])
                   for t in range(1,7)]
        r = list(s.run(packets+[dict(kind='tick',arrival_s=7.)]))[-1]
        self.assertTrue(r['motion']['flag'])
        self.assertFalse(r['alert'])
        self.assertEqual(r['status'],'no_coverage')

    def test_references_do_not_leak_or_vote_for_target(self):
        with self.assertRaises(ValueError):
            ReferenceClock('A',['A','B','C'])
        with self.assertRaises(ValueError):
            ReferenceClock('A',['B','C','C'])
        clock = ReferenceClock('A',['B','C','D'])
        reports = fixes(age=.5,speed=50.)
        for k in 'BCD':
            for f in reports:
                clock.add(k,f)
        self.assertIsNone(clock.correct(reports,along(reports),6.1))
        self.assertFalse(clock.correct(reports,along(reports),6.3)['flag'])
        clock.add('B',replace(reports[-1],point=(1.,2.,3.)))
        self.assertIsNone(clock.correct(reports,along(reports),6.3))

    def test_shared_cache_is_conditional(self):
        def simulate(age,shift,reference_age):
            events = []
            for k in 'ABCD':
                for f in fixes(shift if k=='A' else 0.,age if k=='A' else reference_age,speed=50.):
                    e = report(f.t,f.point[0],velocity_enu_mps=list(f.speed))
                    e['data']['id'] = k
                    events.append(e)
            events.sort(key=lambda x:x['arrival_s'])
            events.append(dict(kind='tick',arrival_s=7.))
            return list(reader('A',reference_ids=list('BCD')).run(events))[-1]
        clean = simulate(.5,0.,.5)
        shifted = simulate(.5,25.,.5)
        private = simulate(.5,0.,0.)
        self.assertFalse(clean['shared_cache_hypothesis']['flag'])
        self.assertTrue(shifted['shared_cache_hypothesis']['flag'])
        self.assertAlmostEqual(shifted['shared_cache_hypothesis']['estimate_m'],25.,places=4)
        self.assertTrue(private['shared_cache_hypothesis']['flag'])
        for r in (clean,shifted,private):
            self.assertFalse(r['motion']['flag'])
            self.assertFalse(r['alert'])
