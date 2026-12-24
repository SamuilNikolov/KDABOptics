"""No-label replay tests for position message association."""
import unittest
from math import cos,sin,radians
from pathlib import Path

from .freshness_trials import draw
from .position_join import Match,Observation,vector_tag
from .position_bridge import Bridge,dispatch
from .position_stream import Adapter,OPTIONS,observation,tape
from .position_trials import schedules,align


class TestPositionJoin(unittest.TestCase):
    def test_position_payload_excluded(self):
        self.assertEqual(observation({'lon':8.,'lat':2.,'h':3.},5.),Observation(5.))
        self.assertEqual(vector_tag((0.,20.,-2.)),(40,0,-4))
        for k in [True,-1,2**63]:
            with self.assertRaises(ValueError):
                observation({'position_token':k},2.)
        for mode in ('key','velocity','track','bits2'):
            c = Match(mode)
            c.observe(5.,Observation(4.9))
            self.assertIsNone(c.choose(5.4,5.1,Observation(5.)))

    def test_ambiguity_and_collision(self):
        def result(mode):
            c = Match(mode)
            c.observe(4.6,Observation(4.5,(10,1,0),11))
            c.observe(5.1,Observation(5.,(10,1,0),27))
            return c.choose(5.4,5.1,Observation(5.,(10,1,0),11))
        self.assertIsNone(result('unique'))
        self.assertIsNone(result('velocity'))
        self.assertIsNone(result('bits4'))
        self.assertEqual(result('bits8'),4.5)
        self.assertEqual(result('key'),4.5)
        self.assertEqual(result('nearest'),5.)

    def test_duplicate_and_old_capture(self):
        clock = Match('key')
        x = Observation(5.,token=1)
        clock.observe(5.2,x)
        clock.observe(5.3,x)
        with self.assertRaises(ValueError):
            clock.observe(5.4,Observation(5.,token=2))
        self.assertEqual(clock.choose(5.6,5.1,x),5.)
        self.assertIsNone(clock.choose(5.7,5.1,x))
        self.assertIsNone(clock.choose(6.4,6.1,x))
        self.assertEqual(clock.log['same_capture'],1)
        with self.assertRaises(ValueError):
            clock.observe(6.3,x)
        with self.assertRaises(ValueError):
            clock.observe(7.,Observation(7.1))

    def test_confirmed_lag_step_releases_at_second_delivery(self):
        b = Bridge('key_confirm')
        def feed(i,lag):
            t = float(i)-.1
            if lag is not None:
                b.observe(i,Observation(t-lag,token=i))
            return b.report(i,i+.2,i,Observation(t,token=i))
        self.assertEqual(feed(1,0.),[(1,.9,1.2,True)])
        self.assertFalse(feed(2,.3))
        prior,next_item = feed(3,.3)
        self.assertEqual(prior[0],2)
        self.assertAlmostEqual(prior[1],1.6)
        self.assertEqual(prior[2:],(3.2,True))
        self.assertEqual(next_item,(3,2.6,3.2,True))
        self.assertFalse(feed(4,None))
        current,later = feed(5,.3)
        self.assertEqual(current[0],4)
        self.assertAlmostEqual(current[1],3.6)
        self.assertEqual(current[2:],(5.2,False))
        self.assertEqual(later[0],5)

    def test_gap_expiry_and_no_backward_correction(self):
        b = Bridge('key_confirm')
        b.observe(1.,Observation(.9,token=1))
        initial = b.report(1,1.2,1.,Observation(.9,token=1))
        self.assertFalse(b.report(2,2.2,2.,Observation(1.9,token=2)))
        self.assertIsNotNone(b.pending)
        b.expire(3.66)
        self.assertIsNone(b.pending)
        b.observe(3.7,Observation(3.5,token=3))
        self.assertEqual(b.report(3,3.9,3.6,Observation(3.5,token=3)),[(3,3.5,3.9,True)])
        self.assertEqual(initial,[(1,.9,1.2,True)])

    def test_unknown_target_and_conflict(self):
        event = dict(kind='report',arrival_s=5.2,data=dict(t=5.,position_t=4.9,id='A',lat=1.))
        self.assertFalse(list(Adapter('B','declared').run([event])))
        other = dict(event,arrival_s=5.4,data=dict(event['data'],lat=1.1))
        with self.assertRaises(ValueError):
            list(Adapter('A','declared').run([event,other]))

    def test_no_payload_dependent_matching(self):
        stream = list(tape('diamond','combined'))
        changed = [dict(e,data=dict(e['data'],lat=0.,lon=1.,h=100.,velocity_enu_mps=[1.,0.,0.]))
                   if e['kind']=='report' else e for e in stream]
        def assignments(events,mode):
            return [(r['arrival_s'],r['data']['position_t'],r['timing']['direct'])
                    for r in Adapter('DEMO',mode).run(events) if r['kind']=='report']
        for mode in OPTIONS:
            self.assertEqual(assignments(stream,mode),assignments(changed,mode))

    def test_auxiliary_misalignment_is_not_a_new_flight(self):
        scene = draw('cross_40_750',76,Path('.'),None)
        base,skew = list(schedules(scene,'cross_40_750',76,('step','skew')))
        self.assertEqual(base[4],skew[4])
        self.assertIs(base[2],skew[2])
        self.assertEqual(align(scene,base[3],'key'),align(scene,skew[3],'key'))

    def test_missing_capture_does_not_refresh_carry(self):
        b = Bridge('key_carry')
        b.observe(5.,Observation(4.5,token=9))
        b.report('first',5.1,5.,Observation(4.9,token=9))
        for i in (6,7):
            item, = b.report(i,i+.1,float(i),Observation(i-.1,token=i))
            self.assertFalse(item[3])
            self.assertAlmostEqual(item[1],i-.5)
        self.assertEqual(b.anchor.ref,'first')
        self.assertFalse(b.report(8,8.1,8.,Observation(7.9,token=8)))
        self.assertIsNone(b.anchor)

    def test_direct_receipt_after_report_cannot_revive_it(self):
        clock = Match('key')
        self.assertIsNone(clock.choose(5.2,5.,Observation(4.9,token=1)))
        clock.observe(5.4,Observation(4.5,token=1))
        self.assertIsNone(clock.choose(5.6,5.,Observation(4.9,token=1)))

    def test_prefix_and_output_shape(self):
        events = list(tape('airbus','cancellation'))
        for mode in OPTIONS:
            full = list(Adapter('DEMO',mode).run(events))
            part = list(Adapter('DEMO',mode).run(events[:-45]))
            self.assertEqual(part,full[:len(part)])
            for row in full:
                if row['kind']=='report':
                    self.assertGreaterEqual(row['arrival_s'],row['timing']['input_s'])
                    self.assertLessEqual(row['data']['position_t'],row['data']['t'])
                    self.assertFalse(set(row['data'])&{'seen_pos','position_token','join_velocity_enu_mps'})

    def test_simulation_and_stream_identical(self):
        scene = draw('cross_40_750',76,Path('.'),None)
        for case,_,source,events,_ in schedules(scene,'cross_40_750',76):
            stream = []
            for now,kind,i,obs in events:
                if now>16.:
                    continue
                row = dict(id='A',position_token=obs.token)
                if kind:
                    row.update(t=float(scene[7][i]),position_t=obs.epoch,index=i)
                else:
                    row.update(capture_s=obs.epoch)
                speed,bearing,z = obs.auxiliary
                row['join_velocity_enu_mps'] = [.5*speed*sin(radians(bearing)),
                                               .5*speed*cos(radians(bearing)),.5*z]
                stream.append(dict(kind='report' if kind else 'position_receipt',arrival_s=now,data=row))
            for mode in OPTIONS:
                if '_' in mode:
                    selected = dispatch(scene,events,mode)[0]
                else:
                    selected = align(scene,events,mode)[0]
                result = list(Adapter('A',mode).run(stream))
                actual = {r['data']['index']:(r['data']['position_t'],r['arrival_s']) for r in result}
                self.assertEqual(selected,actual,(case,mode))
                self.assertEqual(len(result),len(actual))
