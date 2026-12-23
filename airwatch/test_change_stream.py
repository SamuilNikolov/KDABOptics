import json
import unittest

from .arrival import ArrivalQueue
from .change_stream import stream
from .test_memory_stream import reports
from .test_rate_stream import inputs
from .track_stream import stream as baseline


def changed(onset=4.):
    events = inputs()
    for e in events:
        a = e['data']
        if e['kind']=='report' and a['t']>=onset:
            a['h'] += 40.
    return events


class ChangeStreamTests(unittest.TestCase):
    def test_fit_reused_at_correct_decision_and_updated_once(self):
        data = changed()
        frames = list(stream(data,ArrivalQueue(),'A'))
        json.dumps(frames,allow_nan=False)
        rows = reports(frames)
        expected = reports(baseline(data,ArrivalQueue(),'A'))
        for r,ref in zip(rows,expected,strict=True):
            self.assertEqual(r['peak'],ref['regions']['peak'])
            self.assertEqual(r['support'],ref['support'])
            self.assertEqual(r.get('mean_links'),ref.get('mean_links'))
        self.assertFalse(any(r.get('changes') for r in rows[:22]))
        jump, = rows[22]['changes']
        self.assertIn('change5',jump['methods'])
        self.assertEqual(jump['jump_links'],dict(samples=9,unique=6,history_only=3,other=0))
        self.assertAlmostEqual(jump['onset_s'],4.)
        self.assertAlmostEqual(jump['fitted_s'],4.4)
        self.assertAlmostEqual(jump['report_jump_enu_m'][2],40.,places=4)
        self.assertAlmostEqual(jump['optical_jump_right_up_m'][1],40.,places=4)
        later = next(r for r in rows if 'joint5' in r.get('started',[]))
        self.assertEqual(later['changes'][0]['fitted_s'],4.4)
        self.assertGreaterEqual(later['t'],4.4)
        self.assertAlmostEqual(later['since_unique_s'],later['t']-3.8)
        updates = [(r,a) for r in rows for a in r['followups']
                   if 'change5' in a['methods'] and a['first_s']==4.4]
        (r,a), = updates
        self.assertAlmostEqual(a['first_s'],4.4)
        self.assertGreaterEqual(r['t'],4.4+2.2)
        self.assertAlmostEqual(a['center_m'][1],40.,places=4)
        self.assertIn('floor',r['active'])
        self.assertTrue(all('change5' not in f['methods'] for f in r['changes']))

    def test_epoch_and_end_flush(self):
        data = changed()
        for e in data:
            if e['kind']=='frame' and e['data']['t']>=5.:
                e['data']['epoch'] = 2
        frames = list(stream(data,ArrivalQueue(),'A'))
        orphan = [r for f in frames for r in f['unfinished']]
        self.assertTrue(any('change5' in r['methods'] for r in orphan))
        self.assertTrue(all(r['status']=='camera_change' for r in orphan))
        late = list(stream(changed(9.),ArrivalQueue(),'A'))
        self.assertIsNone(late[-1]['decision_s'])
        self.assertEqual(late[-1]['unfinished'][0]['status'],'end_of_input')

    def test_gap_abandons_followup_and_resets_evidence(self):
        data = changed()
        for e in data:
            if e['kind']=='report' and e['data']['t']==5.:
                e['data']['position_valid'] = False
        rows = reports(stream(data,ArrivalQueue(),'A'))
        lost = rows[25]
        self.assertEqual(lost['peak']['status'],'invalid_position')
        self.assertTrue(any('joint5' in a['methods'] and a['status']=='lost_support'
                            for a in lost['followups']))
        self.assertFalse(any(r.get('changes') for r in rows[25:]))
        self.assertFalse(any(r['followups'] for r in rows[26:] if r['t']<=6.8))
        unpaired = reports(stream([e for e in data if e['kind']=='report'],ArrivalQueue(),'A'))
        self.assertEqual(len(unpaired),50)
        self.assertTrue(all(a['peak']['status']=='no_exposure' for a in unpaired))
