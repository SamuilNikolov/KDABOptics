import json
import unittest

from . import elevation_stream, rate_stream, step_stream
from .test_rate_stream import inputs
from .track_benchmark import benchmark
from .track_stream import ArrivalQueue, contributors, discrepancy, stream


def flatten(data,key):
    return [r for frame in data for r in frame[key]]


class TrackStreamTests(unittest.TestCase):
    def test_dropped_packet_has_separate_history_budgets(self):
        events = [e for e in inputs() if e['kind']!='report' or e['data']['t']!=4.2]
        check = benchmark(events,'A',250,1)
        self.assertEqual(check['counts']['reports_released'],49)
        self.assertNotIn('estimated',check['height'])
        self.assertEqual(check['velocity'],{'no_link':3,'estimated':44,'end_of_recording':2})
        velocity = flatten(list(stream(events,ArrivalQueue(),'A')),'velocity')
        post = [r['reported']['status'] for r in velocity if 4.2<r['t']<5.]
        self.assertEqual(post,['accumulating','accumulating','below_threshold'])
        self.assertTrue(check['verified'])

    def test_target_inventory_and_equivalence(self):
        rows = list(stream(inputs(),ArrivalQueue(),'A'))
        json.dumps(rows,allow_nan=False)
        for channel,engine in [('velocity',rate_stream),('height',elevation_stream),('reports',step_stream)]:
            actual = flatten(rows,channel)
            self.assertEqual(len(actual),50)
            kwargs = {'extended':True} if channel=='velocity' else {}
            expected = list(engine.stream(inputs(),ArrivalQueue(),'A',**kwargs))
            if channel=='reports':
                expected = flatten(expected,channel)
                actual = [r['trajectory'] for r in actual]
            for a,b in zip(actual,expected,strict=True):
                self.assertEqual({k:a[k] for k in b},b)
        v = flatten(rows,'velocity')[27]
        self.assertEqual(v['reported']['status'],'discrepancy')
        self.assertEqual(v['segment']['status'],'no_scale')
        self.assertEqual(v['vote_links']['unique'],3)
        good = [r for r in flatten(rows,'height') if r['status']=='estimated']
        self.assertEqual(len(good),11)
        for r in good:
            self.assertEqual(r['links']['unique'],r['samples'])
        steady = flatten(rows,'reports')[-1]
        self.assertEqual(steady['mean_links']['other'],0)
        self.assertFalse(steady['regions']['fast']['persistent'])

    def test_epoch_switch_clears_delayed_results(self):
        events = inputs()
        for e in events:
            if e['kind']=='frame':
                e['data']['epoch'] = 0 if e['data']['t']<5. else 1
        rows = list(stream(events,ArrivalQueue(),'A'))
        for key in ('velocity','height'):
            packets = flatten(rows,key)
            self.assertEqual([p['t'] for p in packets],[i/5 for i in range(50)])
            flushed = [p for p in packets if p['status']=='epoch_change']
            self.assertTrue(flushed)
            self.assertTrue(all(p['epoch']==0 and p['decision_s']>=5.25 for p in flushed))
        self.assertFalse(any(r['status']=='estimated' for r in flatten(rows,'height')))
        self.assertFalse(any(r['trends'] for r in flatten(rows,'reports')))

    def test_missing_position_does_not_carry_link(self):
        data = inputs()
        for e in data:
            if e['kind']=='report' and e['data']['t']==5.:
                e['data']['position_valid'] = False
        rows = list(stream(data,ArrivalQueue(),'A'))
        reports = flatten(rows,'reports')
        self.assertTrue(any(r['health']=='position_unavailable' for r in rows))
        self.assertEqual(reports[25]['regions']['nominal']['status'],'invalid_position')
        self.assertNotEqual(reports[24]['link_sequence'],reports[26]['link_sequence'])
        self.assertFalse(any(r['status']=='estimated' for r in flatten(rows,'height')))
        self.assertEqual(flatten(rows,'velocity')[25]['status'],'invalid_position')

    def test_no_frame_and_competition(self):
        events = [e for e in inputs() if e['kind']=='report']
        queue = ArrivalQueue()
        rows = list(stream(events,queue,'A'))
        self.assertEqual(queue.counts['target_without_exposure'],50)
        for key in ('reports','velocity','height'):
            self.assertEqual(len(flatten(rows,key)),50)
            self.assertTrue(all(r['status']=='no_exposure' for r in flatten(rows,key)))
        events = inputs()
        for e in events:
            if e['kind']=='frame' and e['data']['t']>=5.:
                obs = e['data']['observations']
                obs.append(dict(obs[0],track=2))
        rows = list(stream(events,ArrivalQueue(),'A'))
        self.assertTrue(any(r['link']=='ambiguous' for r in rows))
        for r in flatten(rows,'reports')[25:]:
            self.assertIsNone(r['link_sequence'])
            self.assertNotIn('residual',r)

    def test_recorded_pose_order_and_bounds(self):
        raw = dict(angle_deg=.5,heading_deg=179.,roll_deg=-180.,pitch_deg=-3.,
                   east_m=30.,north_m=-4.,height_m=8.,range_m=-25.)
        out = discrepancy(raw,dict(metric=dict(method='frontal_span',range_m=1000.)))
        self.assertEqual(out['supplemental'],dict(heading_deg=-179.,roll_deg=-180.,pitch_deg=3.))
        self.assertEqual(out['conditional']['ellipsoid_height_m'],-8.)
        self.assertEqual(out['conditional']['range_m'],25.)
        self.assertEqual(contributors(['unique','history_only','unique'],2)['history_only'],1)
        with self.assertRaises(ValueError):
            contributors([],1)
        with self.assertRaises(ValueError):
            list(stream([],ArrivalQueue(),''))
