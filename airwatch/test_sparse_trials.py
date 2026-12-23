from pathlib import Path
import unittest

from sitegeo import llh
from .sparse_trials import draw,histories,replay,inspect
from .sparse_motion import reader
from .sparse_report import observations,validate


class Trials(unittest.TestCase):
    def test_bucket_clock_matches_mixed_stream(self):
        scene = draw('cross_40_750',17,Path('.'),None)
        for p,packets,repeats,shared in histories(scene,'cross_40_750',17):
            if p not in ('late100','late','jitter100'):
                continue
            case = 'back25'
            result = replay(scene,packets,repeats,shared)[case]
            events = [dict(kind='frame',arrival_s=t,data=f) for t,f in scene[5]]
            def send(fix,key,point,repeat=False):
                lon,lat,h = llh(point).tolist()
                row = dict(t=fix.t,id=key,lon=lon,lat=lat,h=h,velocity_enu_mps=list(fix.speed),
                           age_uncertainty_s=fix.uncertainty)
                events.append(dict(kind='report',data=row,arrival_s=fix.arrival))
                if repeat:
                    events.append(dict(kind='report',data=row,arrival_s=fix.arrival+.85))
            for i,(fix,positions) in packets.items():
                send(fix,'A',positions[case],repeats[i])
                events.append(dict(kind='tick',arrival_s=fix.due))
            for _,key,fix in shared or ():
                send(fix,key,fix.point)
            events.sort(key=lambda x:(x['arrival_s'],x['kind']=='tick'))
            actual = list(reader('A',reference_ids=list(map(str,range(9)))).run(events))
            self.assertEqual(len(result),len(actual))
            for u,v in zip(result,actual):
                self.assertEqual(u['alert'],v['alert'])
                self.assertEqual(u['decision_s'],v['decision_s'])
                for field in ('motion','shared_cache_hypothesis'):
                    self.assertEqual(bool(u.get(field)),bool(v.get(field)))
                    if u.get(field):
                        self.assertEqual(u[field]['flag'],v[field]['flag'])
                        self.assertAlmostEqual(u[field]['estimate_m'],v[field]['estimate_m'],places=5)
            validate(inspect(scene,case,result,17))

    def test_direction_and_control(self):
        ctrl = dict(first='',early=0,identity='')
        row = dict(ctrl,opportunities=4,shared_opportunities=1,bounded=[2.,25.,0,17.,33.])
        def outcome(control,truth):
            return next(x for x in observations(row,control,truth) if x[0]=='bounded')
        self.assertEqual(outcome(ctrl,25.)[2:],(2.,0.))
        self.assertIsNone(outcome(ctrl,-25.)[2])
        self.assertIsNone(outcome(row,25.)[2])

    def test_later_update_never_replaces_original_time(self):
        ctrl = dict(first='',identity='',early=0)
        row = dict(first=2.,identity='verified',early=0,errors=[8.,6.,5.1,7.],refit=[2.,5.8])
        result = {key:(flags,t,e) for key,flags,t,e in observations(row,ctrl,0)}
        self.assertEqual(result['rolling'][1:],(5.8,2.))
        self.assertEqual(result['center'][1:],(2.,5.1))
        self.assertTrue(result['rolling'][0]['gained'])
        self.assertFalse(result['center'][0]['gained'])
