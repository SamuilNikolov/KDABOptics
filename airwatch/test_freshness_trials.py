import unittest
from pathlib import Path

from sitegeo import llh
from . import freshness_trials as sim
from .freshness import Stream
from .freshness_demo import demo
from .freshness_report import endpoint,validate


class FreshnessTrialTests(unittest.TestCase):
    def test_portable(self):
        for name in ('squall','heavy'):
            result = demo(name)
            self.assertEqual(result['released'],14)
            self.assertEqual(result['repeats_rejected'],14)
            if name=='squall':
                self.assertAlmostEqual(result['first_decision_s'],6.19,places=2)
                self.assertEqual(result['first_right_up_m'],[24.,9.77])
            else:
                self.assertIsNone(result['first_decision_s'])

    def test_simulated_stream_matches_ordinary_input(self):
        draw = sim.draw('cross_40_750',52,Path('.'),None)
        schedule = draw[6]
        self.assertTrue(set(schedule[1])<=set(schedule[2])<=set(schedule[10]))
        self.assertTrue(set(schedule[1])<=set(schedule[5])<=set(schedule[10]))
        packets,repeat = sim.scenario(draw,'stale',52)
        records = list(sim.trial(draw,'stale',52))
        for hz in (1,5):
            events = [dict(kind='frame',arrival_s=t,data=f) for t,f in draw[5]]
            for i in schedule[hz]:
                if i not in packets:
                    continue
                fix,states = packets[i]
                lon,lat,h = llh(states['up25']).tolist()
                row = dict(t=fix.t,id='A',lon=lon,lat=lat,h=h,velocity_enu_mps=list(fix.speed))
                events.append(dict(kind='report',data=row,arrival_s=fix.arrival))
                events.append(dict(kind='tick',arrival_s=fix.due))
                if repeat[i]:
                    events.append(dict(kind='report',data=row,arrival_s=fix.arrival+.85))
            events.sort(key=lambda e:(e['arrival_s'],e['kind']=='tick'))
            rows = list(Stream('A',hz).run(events))
            result = sim.score(draw,rows,'up25',52)
            item, = [x for x in records if x['method']=='continuous' and x['case']=='up25' and x['hz']==hz]
            for k,v in result.items():
                self.assertEqual(item[k],v,k)
            validate(dict(item,profile='stale',clip='cross_40_750',seed=52))

    def test_control_disqualifies_first_alert(self):
        r = dict(first_s=1.3,identity='verified',case='side25',eligible=3,early=0,seed=0,
                 estimate_right=24.,estimate_up=3.,scheduled=16,delivered=14,released=13,
                 age_explained=0,duplicates=1)
        control = dict(r,first_s='',identity='',case='clean')
        self.assertTrue(endpoint(r,control)[0]['prompt5m'])
        for bad in (dict(control,early=1),dict(control,first_s=8.)):
            self.assertFalse(endpoint(r,bad)[0]['verified_pair'])
        for bad in (dict(r,early=1),dict(r,identity='unknown'),dict(r,identity='wrong')):
            self.assertFalse(endpoint(bad,control)[0]['verified_pair'])
        self.assertFalse(endpoint(dict(r,seed=1),control)[0]['within5m'])
