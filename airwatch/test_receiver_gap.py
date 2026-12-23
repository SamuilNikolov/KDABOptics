import json
import unittest

from .receiver import Receiver
from .test_change_stream import changed
from .test_receiver import values
from .test_source_health import tick
from .unified_stream import stream,ArrivalQueue


def masked(first=3.8,last=4.2,shift=True):
    events = changed(4. if shift else 12.)
    for e in events:
        a = e['data']
        if e['kind']=='frame' and first<=a['t']<last:
            a['observations'] = []
    return events


def fits(events):
    return [r['gap_check'] for r in values(Receiver('A').run(events),'reports') if 'gap_check' in r]


class ReceiverGapTests(unittest.TestCase):
    def test_two_missing_and_retained_identity(self):
        data = masked()+[tick(10.25)]
        results = list(Receiver('A').run(data))
        json.dumps(results,allow_nan=False)
        reports = values(results,'reports')
        gap, = [row['gap_check'] for row in reports if 'gap_check' in row]
        self.assertEqual(gap['optical_bracket_s'],[3.6,4.2])
        self.assertEqual(gap['report_bracket_s'],[3.8,4.])
        self.assertEqual(gap['last_s'],4.6)
        self.assertEqual(gap['links'],dict(samples=11,unique=6,history_only=3,other=2))
        self.assertTrue(gap['policy']['strict'])
        self.assertAlmostEqual(gap['optical_jump_right_up_m'][1],40.,places=4)
        self.assertEqual(reports[18]['changes']['link_epoch'],reports[26]['changes']['link_epoch'])
        self.assertNotEqual(reports[18]['link_sequence'],reports[26]['link_sequence'])
        self.assertEqual(reports[26]['regions']['peak']['epoch'],reports[26]['link_sequence'])
        self.assertNotIn('active',reports[23]['changes'])
        ref = list(stream(data,ArrivalQueue(),'A'))
        for key in ('reports','height','velocity'):
            for a,b in zip(values(results,key),values(ref,key),strict=True):
                if b.get('status')=='end_of_recording':
                    self.assertIsNone(b['decision_s'])
                    b = dict(b,decision_s=10.25)
                self.assertEqual({k:v for k,v in a.items() if k!='gap_check'},b)

    def test_negative_and_shorter_gap(self):
        quiet, = fits(masked(shift=False))
        self.assertFalse(any(quiet['policy'].values()))
        shorter, = fits(masked(first=4.))
        self.assertEqual(shorter['missing'],1)
        self.assertTrue(shorter['policy']['guarded'])
        self.assertFalse(fits(masked(last=4.4)))

    def test_no_bridge_across_invalid_fix_camera_or_identity(self):
        for cause in ('no_fix','camera','competitor','stall','skipped'):
            data = masked()
            with self.subTest(cause=cause):
                if cause=='stall':
                    data = [e for e in data if e['kind']!='frame' or not 3.8<=e['data']['t']<4.2]
                if cause=='skipped':
                    data = [e for e in data if e['kind']!='report' or e['data']['t']!=4.]
                for e in data:
                    a = e['data']
                    if cause=='no_fix' and e['kind']=='report' and a['t']==4.:
                        a['position_valid'] = False
                    if cause=='camera' and e['kind']=='frame' and a['t']>=4.:
                        a['epoch'] = 2
                    if cause=='competitor' and e['kind']=='frame' and a['t']==4.:
                        a['observations'] = [dict(track=k,eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.])
                                             for k in (1,2)]
                self.assertFalse(fits(data))
