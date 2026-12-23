import json
import unittest

from .arrival import ArrivalQueue
from .source_health import Watch
from .test_rate_stream import inputs


def tick(t):
    return dict(kind='tick',arrival_s=t)


def packet(t,identifier='A',delay=0.,**fields):
    r = dict(id=identifier,t=t,lon=-81.,lat=29.,h=10.)
    r.update(fields)
    return dict(kind='report',arrival_s=t+delay,data=r)


def image(t,items=None):
    return dict(kind='frame',arrival_s=t,data=dict(t=t,observations=items or []))


class WatchTests(unittest.TestCase):
    def test_missing_input_and_blank_frames(self):
        events = [tick(0.),image(0.,[{}]),packet(0.),tick(.25),image(.3),tick(.55),tick(.8),
                  packet(.85,'B'),tick(1.),tick(2.)]
        status = list(Watch('A').follow(events))
        self.assertEqual([(s['report']['state'],s['camera']['state']) for s in status],[
            ('awaiting','awaiting'),('available','observations'),('available','empty'),
            ('available','silent'),('silent','silent')])
        self.assertEqual(status[-1]['report']['last_arrival_s'],0.)
        self.assertEqual(status[-1]['target_released'],{'available':1})

    def test_deadline_late_conflict_and_explicit_loss(self):
        events = [tick(0.),packet(0.,delay=.25),tick(.25),packet(.4,position_valid=False),
                  tick(.65),packet(.8),packet(.8,h=11.),tick(1.05),
                  packet(1.2,delay=.5),tick(1.8),packet(2.),tick(2.25)]
        status = list(Watch('A').follow(events))
        self.assertEqual([s['report']['state'] for s in status],[
            'awaiting','available','no_fix','conflict','traffic_without_fresh_data','available'])
        self.assertEqual(status[-1]['target_released'],{'available':2,'conflict':1,'no_fix':1})
        self.assertEqual(status[-1]['delivery'],{'report_late':1,'report_conflict':1})
        json.dumps(status,allow_nan=False)

    def test_does_not_complete_without_a_tick(self):
        w = Watch('A')
        self.assertEqual(list(w.follow([packet(0.),image(0.)])),[])
        with self.assertRaises(ValueError):
            list(w.follow([tick(1.)]))
        self.assertEqual(list(Watch('A').follow([tick(0.),tick(2.)]))[-1]['camera']['state'],'silent')
        with self.assertRaises(ValueError):
            list(Watch('A').follow([tick(1.),tick(.9)]))

    def test_long_camera_outage_bounded(self):
        rows = [packet(i*.2) for i in range(1200)]+[tick(241.)]
        w = Watch('A')
        state = list(w.follow(rows))[-1]
        self.assertEqual(len(w.feed.points['A']),512)
        self.assertEqual(state['target_released'],{'available':1200})
        self.assertEqual(state['camera']['state'],'silent')

    def test_queue_equivalence(self):
        events = inputs()+[tick(12.)]
        w = Watch('A')
        list(w.follow(events))
        q = ArrivalQueue()
        list(q.frames(events))
        self.assertEqual(w.counts,q.counts)
        self.assertEqual(w.feed.stamps,q.feed.stamps)
