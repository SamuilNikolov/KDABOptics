"""Timing invariants and independent replay checks on bundled demo tracks."""
from pathlib import Path
import unittest

from .freshness_trials import draw
from .late_clock import Report
from .receiver_clock import ReceiverClock,combine,dispatch,POLICIES,INGRESS
from .receiver_stream import ReceiverJoin,demo,example
from .receiver_trials import variants,CASES,ADDITIONAL
from .receiver_results import score


class ReceiverTests(unittest.TestCase):
    def test_first_delivery_precedes_snapshot(self):
        for method,target in [('strict',9.4),('arrival',9.42),('embedded',9.41)]:
            c = ReceiverClock(method)
            c.tag('x',9.41,9.432,9.403)
            c.tag('x',9.41,9.6,9.403)
            c.report(Report('x',10.,9.9,10.2))
            self.assertFalse(c.release(10.2))
            r, = c.release(10.2,True)
            self.assertTrue(r.matched)
            self.assertAlmostEqual(r.epoch,target)
            self.assertEqual(r.released,10.2)
            self.assertEqual(c.counts['duplicate_tag'],1)

    def test_calibration_and_order(self):
        for args in [('bad',),('strict',.01,0.),('strict',.01,.1,float('nan'))]:
            with self.assertRaises(ValueError):
                ReceiverClock(*args)
        c = ReceiverClock('strict')
        for key,t,g in [('',1.,1.),('x',float('nan'),1.),('x',1.,float('inf'))]:
            with self.assertRaises(ValueError):
                c.tag(key,t,1.,g)
        with self.assertRaises(ValueError):
            c.release(.99)

    def test_agreement_is_not_transitive(self):
        self.assertIsNone(combine((.1,0.,.05),.08))
        self.assertIsNone(combine((0.,.1,.2),.08))
        self.assertEqual(combine((.05,0.,.07),.08),.05)
        self.assertAlmostEqual(combine((.19,.2,0.),.08),.195)
        self.assertAlmostEqual(combine((.1,.12,.4),.08),.11)

    def test_bad_tag_blocks_imputation_even_with_good_history(self):
        for fault in ('absent','conflict','missing','future','old','clock','wrong_key'):
            c = ReceiverClock('strict')
            c.tag('1',9.5,9.52,9.503)
            c.report(Report('1',10.,9.9,10.1))
            self.assertTrue(c.release(10.3)[0].matched)
            if fault!='absent':
                ingress = dict(missing=None,future=10.62,old=4.).get(fault,10.503)
                c.tag('other' if fault=='wrong_key' else '2',
                      10.1 if fault=='clock' else 10.5,10.52,ingress)
                if fault=='conflict':
                    c.tag('2',10.5,10.55,10.504)
            c.report(Report('2',11.,10.9,11.1))
            out, = c.release(12.)
            self.assertFalse(out.matched)
            if fault in ('absent','wrong_key'):
                self.assertIsNotNone(out.epoch)
                self.assertEqual(out.support,1)
            else:
                self.assertIsNone(out.epoch)
                self.assertEqual(c.counts['withheld'],1)

    def test_timing_boundary_is_inclusive_only_at_tick(self):
        for epsilon in (0.,.0001):
            c = ReceiverClock('strict')
            c.report(Report('x',10.,9.9,10.1))
            limit = 10.1+c.hold
            ready = c.release(limit+epsilon)
            c.tag('x',9.4,limit+epsilon,9.403)
            ready.extend(c.release(limit+epsilon,True))
            out, = ready
            self.assertEqual(out.released,limit)
            self.assertEqual(out.matched,epsilon==0.)
            self.assertEqual(c.counts['late'],int(epsilon>0.))

    def test_replay_and_stream_match_on_all_faults(self):
        name = 'cross_40_750'
        scene = draw(name,7,Path('.'),None)
        for case,_,_,_,events in variants(scene,name,7,CASES+ADDITIONAL):
            tape = []
            for t,kind,data in events:
                if kind==0:
                    key,epoch,ingress = data
                    row = dict(id='A',position_key=key,position_t=epoch,ingress_s=ingress)
                else:
                    row = dict(id='A',t=data.snapshot,position_key=data.key,position_t=data.declared)
                tape.append(dict(kind='report' if kind else 'position_tag',arrival_s=t,data=row))
            tape.append(dict(kind='tick',arrival_s=tape[-1]['arrival_s']+2.))
            for method in POLICIES+INGRESS:
                estimates,_ = dispatch(events,method)
                expected = [(r.report.key,r.epoch,r.released) for r in estimates if r.epoch is not None]
                actual = [(r['data']['position_key'],r['data']['position_t'],r['arrival_s'])
                          for r in ReceiverJoin('A',method).run(tape) if r['kind']=='report']
                self.assertEqual(expected,actual,(case,method))

    def test_no_future_or_synthetic_tick(self):
        events = example('airbus','hidden','clock')
        for method in POLICIES+INGRESS:
            full = list(ReceiverJoin('DEMO',method).run(events))
            part = list(ReceiverJoin('DEMO',method).run(events[:len(events)//2]))
            self.assertEqual(part,full[:len(part)])
        r = next(e for e in events if e['kind']=='report')
        j = ReceiverJoin('DEMO')
        self.assertEqual(list(j.run([r])),[])
        self.assertEqual(j.summary()['pending'],1)

    def test_no_second_chance_or_credit_on_firing_controls(self):
        def hit(t,x,verified=True):
            return [t,False,True,verified,x,4.,False]
        trial = {'0':[],'25':[hit(2.,23.,False),hit(3.,25.)],'-25':[hit(3.,-27.),hit(4.,-29.)]}
        for rule in ('camera','repeat'):
            result = score(trial,rule)
            self.assertEqual((result['wrong'],result['within5'],result['behind']),(1,1,1))
        trial['0'] = [hit(2.,-15.)]
        self.assertEqual(score(trial,'camera')['signed'],0)
        self.assertEqual(score(trial,'repeat')['signed'],1)
        self.assertEqual(score(trial,'guard')['raw'],0)

    def test_common_delay_can_fool_even_strict_mode(self):
        clean = list(demo('strict','normal'))
        self.assertTrue(all(r['first_m'] is None for r in clean if r['imposed_m']==0))
        self.assertTrue(all(abs(r['first_m']-25)<5 for r in clean if r['imposed_m']==25))
        shared = list(demo('strict','shared'))
        self.assertTrue(any(r['first_m'] for r in shared if r['imposed_m']==0))
        self.assertTrue(all(r['withheld'] for r in demo('strict','normal',wire=.1)))
