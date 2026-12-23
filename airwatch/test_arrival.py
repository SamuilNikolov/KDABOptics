from copy import deepcopy
import unittest

from sitegeo import llh
from .arrival import ArrivalQueue,compare
from .integrity import Feed,stream
from .test_integrity import observation


def report(t,arrival,x=0.,key='A'):
    lon,lat,h = llh([x,1000.,0.])
    data = dict(t=t,id=key,lon=float(lon),lat=float(lat),h=float(h))
    return dict(kind='report',arrival_s=arrival,data=data)


def frame(t,arrival):
    o = observation(1,0.)
    o['ray_enu'] = o['ray_enu'].tolist()
    return dict(kind='frame',arrival_s=arrival,data=dict(t=t,observations=[o]))


def tick(t):
    return dict(kind='tick',arrival_s=t)


class ArrivalTests(unittest.TestCase):
    def test_reordering_is_identical_to_ideal_capture_in_measurement_time(self):
        items,frames,feed = [],[],Feed()
        for i in range(300):
            t = i/30.
            f = frame(t,t+(.055 if i%2==0 else .004))
            frames.append(f['data'])
            items.append(f)
            if i%6==0:
                p = report(t,t+(.225 if i%12==0 else .01),25. if t>=4 else 0.)
                items.append(p)
                feed.add(p['data'])
            items.append(tick(t+.25))
        q = ArrivalQueue()
        replay = list(compare(sorted(items,key=lambda x:x['arrival_s']),q))
        baseline = list(stream(frames,feed))
        self.assertGreater(q.counts['report_reordered'],0)
        self.assertGreater(q.counts['frame_reordered'],0)
        self.assertEqual(len(replay),len(baseline))
        for a,b in zip(replay,baseline,strict=True):
            self.assertAlmostEqual(a['delivery']['deadline_s']-a['t'],.25)
            for k in ('integrity','scene_check','report_health','unmatched'):
                self.assertEqual(a[k],b[k])

    def test_delayed_measurement_never_rewrites_released_results(self):
        q = ArrivalQueue(.2)
        items = [frame(1,1.),tick(1.2),report(1.,1.201),frame(1.1,1.202),tick(1.5)]
        a,b = compare(items,q)
        self.assertFalse(a['report_health'] or b['report_health'])
        self.assertNotIn('report_late',a['delivery']['counts'])
        self.assertEqual(q.counts['report_late'],1)
        self.assertEqual(b['delivery']['decision_s'],1.5)

    def test_no_future_position_and_no_relaxed_alignment(self):
        q = ArrivalQueue(.25)
        items = [frame(1,1),report(1.01,1.02),frame(1.1,1.12),tick(2.)]
        a,b = compare(items,q)
        self.assertNotIn('A',a['report_health'])
        self.assertEqual(b['report_health']['A'],'recent')
        self.assertEqual(b['integrity'][0]['status'],'no_aligned_report')

    def test_conflict_marks_unavailable_and_duplicate_is_not_a_vote(self):
        q = ArrivalQueue()
        a,b = report(.2,.25),report(.2,.26,40)
        r, = compare([a,deepcopy(a),b,frame(.2,.29),tick(.5)],q)
        self.assertEqual(r['report_health']['A'],'position_unavailable')
        self.assertEqual(len(q.feed.stamps['A']),1)
        self.assertEqual(q.counts['report_duplicate'],1)
        self.assertEqual(q.counts['report_conflict'],1)

    def test_inclusive_deadline_and_explicit_end_of_replay(self):
        q = ArrivalQueue(.2)
        items = [frame(.7,.8),report(.7,.9),tick(.9),report(.7,.9,20),frame(1.,1.)]
        a,b = compare(items,q)
        self.assertEqual(a['report_health']['A'],'recent')
        self.assertEqual(q.counts['report_late'],1)
        self.assertFalse(a['delivery']['simulated_flush'])
        self.assertTrue(b['delivery']['simulated_flush'])
        self.assertAlmostEqual(b['delivery']['decision_s'],1.2)

    def test_zero_hold_and_input_lifecycle(self):
        q = ArrivalQueue(0)
        out, = compare([frame(1.,1.),report(1.,1.),tick(1.)],q)
        self.assertEqual(out['delivery']['latency_s'],0.)
        self.assertEqual(out['report_health']['A'],'recent')
        with self.assertRaises(ValueError):
            list(q.frames([]))
        for value in (-1.,float('nan'),float('inf'),6.,True):
            with self.assertRaises(ValueError):
                ArrivalQueue(value)
        with self.assertRaises(ValueError):
            list(ArrivalQueue().frames([tick(2.),tick(1.)]))

    def test_bounded_queue_and_bad_clocks(self):
        q = ArrivalQueue(.25,capacity=1)
        items = [report(2.,1.),frame(.5,1.),frame(1.,1.),report(1.,1.),tick(1.25)]
        out, = compare(items,q)
        self.assertFalse(out['report_health'])
        for k in ('report_future','frame_late','report_overflow'):
            self.assertEqual(q.counts[k],1)
        self.assertEqual(len(q.pending),0)

    def test_conflicting_frames_are_withheld(self):
        q = ArrivalQueue()
        a,b = frame(0.,0.),frame(0.,.05)
        b['data']['observations'] = []
        self.assertFalse(list(compare([a,deepcopy(a),b],q)))
        self.assertEqual(q.counts['frame_conflict'],1)
        self.assertEqual(q.counts['frame_duplicate'],1)
