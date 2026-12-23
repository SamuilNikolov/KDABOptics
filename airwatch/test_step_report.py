from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np

from .reserve_protocol import digest,identifier,write_once
from .step_availability import reason
from .step_campaign import ARMS,ORDERS
from .step_evidence import StepHistory
from .step_replay import events,score
from .step_report import RADIUS95,accuracy,collect,counts,summarize
from .test_step_campaign import label_inputs
from .test_step_replay import setup


class AvailabilityTests(unittest.TestCase):
    def test_opportunity_agrees_with_streaming_scans(self):
        for missing in ((),(144,),(150,),(120,162)):
            frames,feed = setup([25.,0.,0.],missing)
            times = feed.stamps['A']
            seen = {}
            events(frames,feed,5,orders=(1,),opportunities=seen)
            model = StepHistory(5)
            eligible = {t for t in times if reason(times,t,model,model.max_gap)=='eligible'}
            self.assertEqual(eligible,seen[1])

    def test_explain_and_partition_opportunities(self):
        m = StepHistory(1)
        for skip,result in [([6],'at_change'),([4],'before'),([8],'after'),([0,1,2],'history'),
                            (list(range(7,16)),'undelivered'),([],'eligible')]:
            t = np.delete(np.arange(16),skip)
            self.assertEqual(reason(t,7,m,1.5),result)
        with self.assertRaises(ValueError):
            reason([1,2,2],2,m,1.5)


class SummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        clip,feed,state,delta = label_inputs()
        found,windows = events(clip['optical'],feed,5)
        base = dict(alert_s=1.6,usable=10,prior=True,pre_alarm=0,wrong_link=0,unverified_link=0)
        cls.hit = dict(score(clip,state,delta,5,'side25',0,1,found[1],windows[1],{5.}),baseline=base)
        cls.miss = dict(score(clip,state,delta,5,'side25',1,1,[],0,set()),
                        baseline=dict(base,alert_s=None,usable=0))

    def test_paired_denominators_and_latency(self):
        both,neither = self.hit,self.miss
        rows = [both,neither,dict(both,baseline=neither['baseline']),dict(neither,baseline=both['baseline'])]
        result = counts(rows)
        self.assertEqual(result['windows'],4)
        self.assertEqual(result['clips'],1)
        self.assertEqual(result['eligible'],2)
        self.assertEqual(result['either'],3)
        for k in ('both','neither','guarded_only','baseline_only','guarded_faster','verified_and_baseline'):
            self.assertEqual(result[k],1)
        self.assertEqual(result['paired_gain_s_p50'],1.)
        self.assertEqual(result['verified_delay_s_p50'],.6)
        self.assertEqual(result['within_5m'],2)
        self.assertEqual(result['optical_within_5m'],2)
        self.assertEqual(counts([neither])['paired_gain_s_p50'],None)

    def test_wrong_time_and_wrong_identity(self):
        cases = [self.miss,dict(self.hit,correct_link=False),
                 dict(self.hit,event_aligned=False,guarded_aligned=False)]
        data = counts(cases)
        self.assertEqual(data['guarded'],2)
        self.assertEqual(data['unverified_support'],1)
        self.assertEqual(data['verified_support'],0)
        self.assertEqual(data['within_5m'],1)
        audit = accuracy(cases)
        self.assertEqual(audit['vector_error_m_n'],1)
        self.assertEqual(audit['linked_plane_m_n'],0)
        self.assertIsNone(audit['supported_plane_m_p50'])
        self.assertEqual(audit['windows'],3)

    def test_no_step_known_controls(self):
        for case in ('clean','noisy','drift2'):
            rows,errors = summarize([dict(self.hit,case=case)])
            self.assertEqual(errors,[])
            for r in rows:
                self.assertEqual(r['guarded'],1)
                self.assertIsNone(r['aligned'])
                self.assertIsNone(r['within_5m'])

    def test_conditioning_and_sign(self):
        rows = [self.hit,dict(self.hit,seed=1,scaled_error=RADIUS95+.01,east_m=23.)]
        decisions,details = summarize(rows)
        overall, = [r for r in details if r['scope']=='all']
        self.assertEqual(overall['inside_nominal_95'],1)
        self.assertEqual(overall['east_m_bias'],-1.)
        self.assertEqual(len(decisions),6)
        self.assertEqual(sorted(r['scope'] for r in details),['all','negative','positive'])

    def test_partial_never_accepts_holes_or_changed_cameras(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src,steps = root/'source',root/'steps'
            for folder in (src,steps):
                (folder/'jobs').mkdir(parents=True)
            cameras = {}
            for i in range(24):
                path = src/f'WX_phase_{i}.json'
                write_once(path,dict(test=i))
                cameras[path.stem] = digest(path)
            plan = dict(repeats=1,rates=[1,2,5,10],clips=cameras)
            write_once(src/'plan.json',plan)
            write_once(steps/'plan.json',dict(plan,source=identifier(plan),cases=list(ARMS),orders=list(ORDERS)))
            for i in range(96):
                (src/'jobs'/f'{i:05d}.json').touch()
            self.assertEqual(collect(src,steps,partial=True),[])
            with self.assertRaisesRegex(ValueError,'incomplete'):
                collect(src,steps)
            (steps/'jobs'/'00001.json').touch()
            with self.assertRaisesRegex(ValueError,'incomplete'):
                collect(src,steps,partial=True)
            path.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'optical input'):
                collect(src,steps,partial=True)
