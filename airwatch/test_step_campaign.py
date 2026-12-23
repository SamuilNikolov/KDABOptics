import unittest
import numpy as np

from .cadence_campaign import CASES
from .reserve_protocol import identifier
from .step_campaign import ARMS,BASELINE,ORDERS,check,reference
from .step_replay import events,score
from .test_step_replay import setup


def label_inputs():
    frames,feed = setup([25.,0.,-10.])
    # Move clock origin to put the step at replay time 7 s, preserving packet timestamps.
    clip = dict(phase='departure',weather='WX_Test',actor='DA42',
                optical=[dict(t=-2.,observations=[])]+frames,targets=[[]]+[['DA42'] for _ in frames])
    stamps = np.array(feed.stamps['A'])
    ray = np.tile([0.,1.,0.],(len(stamps),1))
    right = np.tile([1.,0.,0.],(len(stamps),1))
    state = (None,stamps,None,None,ray,right,np.zeros(len(stamps),bool))
    delta = (stamps>=5.)[:,None]*[25.,0.,-10.]
    return clip,feed,state,delta


class StepCampaignTests(unittest.TestCase):
    def test_link_truth_only_affects_scoring(self):
        clip,feed,state,delta = label_inputs()
        seen = {}
        found,windows = events(clip['optical'],feed,5,opportunities=seen)
        for order in ORDERS:
            def measure():
                return score(clip,state,delta,5,'side25',0,order,found[order],windows[order],seen[order])
            row = measure()
            self.assertTrue(row['eligible'] and row['correct_link'] and row['support'])
            self.assertTrue(row['guarded_aligned'] and row['event_aligned'])
            for k in ('plane_error_m','horizontal_error_m','vertical_error_m'):
                self.assertAlmostEqual(row[k],0.,places=5)
            # Spoil one earlier reference while leaving the peak frame untouched.
            clip['targets'][found[order][0]['frames'][0]] = ['C172P']
            self.assertEqual(measure(),dict(row,correct_link=False))
            clip['targets'][found[order][0]['frames'][0]] = ['DA42']

    def test_dropped_onset_or_whole_interval(self):
        clip,feed,state,delta = label_inputs()
        state[-1][25] = True
        row = score(clip,state,delta,5,'loss_side25',1,1,[],0,{5.2})
        self.assertTrue(row['delivered'] and row['eligible'])
        state[-1][25:] = True
        row = score(clip,state,delta,5,'loss_side25',1,1,[],0,{5.2})
        self.assertFalse(row['delivered'] or row['eligible'])
        self.assertIsNone(row['expected_m'])

    def test_first_peak_and_first_guarded_response(self):
        clip,feed,state,delta = label_inputs()
        found,windows = events(clip['optical'],feed,5)
        event, = found[1]
        early = dict(event,onset_s=4.8,decision_s=5.4,time_guarded=False)
        row = score(clip,state,delta,5,'side25',0,1,[early,event],windows[1],{4.8,5.})
        self.assertFalse(row['event_aligned'])
        self.assertTrue(row['guarded_aligned'])
        self.assertAlmostEqual(row['guarded_delay_s'],.6)
        self.assertAlmostEqual(row['peak_delay_s'],.4)

    def test_matched_cadence_and_tamper_detection(self):
        key = dict(plan='abc',clip='WX_Test_departure_DA42',seed=1,hz=2)
        source = [dict(case=k,hz=2,setting=h,sign=-1,usable=h,matched_packets=5,linked=6,
                       prior=True,wrong_link=0,unverified_link=0,pre_alarm=0,alert_s=None,
                       uncorrected_s=None,gap_s=None,recovery_s=None)
                  for h in (2,5) for k in CASES]
        obj = dict(key=key,hash=identifier(source),rows=source)
        ref = reference(obj,dict(source='abc'),1,key['clip'],2)
        self.assertEqual(set(ref),set(ARMS))
        self.assertEqual(set(ref['delay']),set(BASELINE))
        self.assertEqual(ref['delay']['usable'],2)
        clip,_,state,delta = label_inputs()
        rows = [dict(score(clip,state,delta,2,k,1,m,[],0,set()),baseline=ref[k])
                for k in ARMS for m in ORDERS]
        result = dict(rows=rows,key=key,hash=identifier(rows))
        check(result,key,ref)
        rows[-1]['baseline'] = dict(ref[ARMS[-1]],usable=5)
        with self.assertRaisesRegex(ValueError,'changed step'):
            check(result,key,ref)
        result['hash'] = identifier(rows)
        with self.assertRaisesRegex(ValueError,'unpaired'):
            check(result,key,ref)
        rows.pop()
        result['hash'] = identifier(rows)
        with self.assertRaisesRegex(ValueError,'missing'):
            check(result,key,ref)
