from dataclasses import replace
from pathlib import Path
import unittest

import numpy as np

from .freshness_trials import draw
from .late_clock import DelayedClock,GRID,HOLDS,FIXED,PRIOR,Report,likelihood,posterior,transition
from .late_stream import Join,demo_events
from .late_trials import design,dispatch
from .late_pairs import paired,se


class TestDelayedClock(unittest.TestCase):
    def test_joint_first_decision_checks_link_and_control(self):
        def hit(distance,label='verified',early=0):
            return [1.,early,label,6,[4.,distance]]
        rows = {'25':[hit(25.,'ambiguous'),hit(26.)],'-25':[hit(-30.)],'0':[]}
        np.testing.assert_equal(paired(rows,'joint'),[0,.5,.5,0,1])
        np.testing.assert_equal(paired(rows,'bias'),[0,1,1,1,1])
        rows['0'] = [hit(-18.)]
        np.testing.assert_equal(paired(rows,'joint'),[1,0,0,0,0])
        rows['0'] = []
        rows['-25'] = [hit(-25.,early=1)]
        np.testing.assert_equal(paired(rows,'joint'),np.zeros(5))

    def test_paired_standard_error(self):
        # Two strata with standard errors 1 and 0, equally weighted.
        np.testing.assert_allclose(se([[[0],[2]],[[9],[9]]]),[.5])
        with self.assertRaises(ValueError):
            se([[[2]]])

    def test_same_deadline_conflicts_do_not_revive_missing_reference(self):
        c = DelayedClock('eager')
        c.report(Report('r',10.,9.9,10.1))
        c.tag('r',9.5,10.2)
        c.tag('r',9.6,10.2)
        e, = c.release(10.2,True)
        self.assertIsNone(e.epoch)
        self.assertFalse(e.matched)

    def test_lost_tag_is_not_a_negative_measurement(self):
        r = Report('r',10.,9.9,10.1)
        for mode in set(HOLDS)-{'declared'}:
            c = DelayedClock(mode)
            c.report(r)
            e, = c.release(12.)
            self.assertIsNone(e.epoch)
            self.assertFalse(e.matched)
            self.assertEqual(c.counts['unavailable'],1)

    def test_smoother_matches_joint_enumeration(self):
        a,b = .1,.48
        weight = transition(1)
        joint = (PRIOR*likelihood(a))[:,None,None]*weight[:,:,None]*weight[None,:,:]*likelihood(b)
        probs = joint.sum(axis=(0,2))/joint.sum()
        expected = GRID[np.searchsorted(np.cumsum(probs),[.1,.5,.9])]
        np.testing.assert_allclose(expected,posterior({1.:a,3.:b},2.))
        np.testing.assert_allclose(transition(6).sum(axis=1),1.)
        self.assertTrue(np.all(transition(6)>0.))

    def test_report_before_tag(self):
        clock = DelayedClock('filter_wait')
        r = Report('one',5.,4.9,5.1)
        clock.report(r)
        t = r.arrival+clock.hold
        self.assertEqual(clock.release(t),[])
        clock.tag(r.key,4.55,t)
        e, = clock.release(t,True)
        self.assertTrue(e.matched)
        self.assertAlmostEqual(e.epoch,4.55,delta=.06)
        self.assertEqual(e.released,t)
        self.assertFalse(clock.pending)

    def test_late_information_never_rewrites_an_answer(self):
        c = DelayedClock('filter')
        c.report(Report('1',7.,6.9,7.2))
        answer, = c.release(7.2,True)
        self.assertIsNone(answer.epoch)
        c.tag('1',6.55,7.3)
        c.report(Report('2',8.,7.9,8.1))
        next_answer, = c.release(8.1,True)
        self.assertIsNone(answer.epoch)
        self.assertAlmostEqual(next_answer.epoch,7.55,delta=.1)
        self.assertFalse(next_answer.matched)
        self.assertEqual(c.counts['late'],1)

    def test_conflict_reorder_and_expiry(self):
        c = DelayedClock('matched_wait')
        c.tag('q',4.7,5.)
        c.tag('q',4.6,5.1)
        r = Report('q',5.,4.9,5.2)
        c.report(r)
        c.report(replace(r,arrival=5.3))
        self.assertEqual(c.counts['duplicate_report'],1)
        with self.assertRaises(ValueError):
            c.report(replace(r,arrival=5.4,declared=4.8))
        answer, = c.release(6.)
        self.assertIsNone(answer.epoch)
        with self.assertRaises(ValueError):
            c.release(5.)
        c.tag('late',6.3,7.)
        c.report(Report('late',7.,6.8,9.))
        answer, = c.release(10.)
        self.assertIsNone(answer.epoch)
        self.assertEqual(c.counts['expired'],1)

    def test_duplicate_payload(self):
        x = dict(kind='report',arrival_s=1.2,data=dict(position_key='x',t=1.,id='A',seen_pos=.1,lon=3.))
        y = dict(x,arrival_s=1.3,data=dict(x['data'],lon=3.1))
        with self.assertRaises(ValueError):
            list(Join('A','filter_wait').run([x,y]))

    def test_prefix_and_packet_conservation(self):
        tape = demo_events('airbus','hidden')
        for mode in HOLDS:
            all_rows = list(Join('DEMO',mode).run(tape))
            prefix = list(Join('DEMO',mode).run(tape[:len(tape)//2]))
            self.assertEqual(prefix,all_rows[:len(prefix)])
            times = [r['arrival_s'] for r in all_rows]
            self.assertEqual(times,sorted(times))
            releases = [r for r in all_rows if r['kind']=='report']
            self.assertEqual(len(releases),len({r['data']['position_key'] for r in releases}))
            self.assertTrue(all(r['data']['position_t']<=r['data']['t'] for r in releases))
            for r in releases:
                wait = r['arrival_s']-r['timing']['input_s']
                self.assertGreaterEqual(wait,0.)
                self.assertLessEqual(wait,HOLDS[mode]+1.e-6)
                if mode in FIXED:
                    self.assertAlmostEqual(wait,HOLDS[mode])

    def test_early_trigger_can_reorder_but_never_backdate(self):
        clock = DelayedClock('eager_long')
        clock.report(Report('first',5.,4.9,5.1))
        clock.tag('second',5.8,6.01)
        clock.report(Report('second',6.,5.9,6.1))
        self.assertEqual(clock.release(6.1),[])
        second, = clock.release(6.1,True)
        self.assertEqual(second.released,6.1)
        self.assertEqual(second.report.key,'second')
        clock.tag('first',4.8,6.2)
        first, = clock.release(6.3)
        self.assertEqual(first.released,6.2)
        self.assertEqual(first.report.key,'first')
        self.assertTrue(first.matched)

    def test_hybrid_uses_valid_tag_and_waits_out_invalid(self):
        clock = DelayedClock('hybrid')
        clock.report(Report('one',5.,4.9,5.1))
        clock.tag('one',4.62,5.2)
        answer, = clock.release(5.3)
        self.assertEqual((answer.released,answer.epoch),(5.2,4.62))
        clock.report(Report('two',6.,5.9,6.1))
        clock.tag('two',4.9,6.2)
        self.assertFalse(clock.release(6.3))
        answer, = clock.release(6.6)
        self.assertFalse(answer.matched)
        self.assertAlmostEqual(answer.released,6.55)
        self.assertIsNotNone(answer.epoch)

    def test_stream_and_replay_same_epochs(self):
        scene = draw('cross_40_750',23,Path('.'),None)
        for p,start,s,raw,truth,events in design(scene,'cross_40_750',23):
            if p not in ('step','mispaired','sparse'):
                continue
            tape = []
            for t,kind,data in events:
                if kind==0:
                    key,value = data
                    row = dict(id='A',position_key=key,position_t=value)
                else:
                    row = dict(id='A',t=data.snapshot,position_key=data.key,position_t=data.declared)
                tape.append(dict(kind='report' if kind else 'position_tag',arrival_s=t,data=row))
            tape.append(dict(kind='tick',arrival_s=events[-1][0]+2.))
            for mode in HOLDS:
                expected = [(r.report.key,r.epoch) for r in dispatch(events,mode) if r.epoch is not None]
                actual = [(r['data']['position_key'],r['data']['position_t'])
                          for r in Join('A',mode).run(tape) if r['kind']=='report']
                self.assertEqual(actual,expected)
