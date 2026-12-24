import math
import unittest
from dataclasses import replace

from .freshness import Fix
from .position_stream import tape
from .revision_model import (POINTS,centre,calibrate,interval,load,train,worst,
                             response_truth,tolerance)
from .revision_stream import Review
from .track_revision import HORIZONS,TrackRevision,refit


def trajectory(step,phase=0.):
    times = [0.,.8,1.6,3.1,4.7,5.2,7.3,8.]
    return [Fix(t+phase,t+phase+.25,
                (1000.+40*t+.5*t*t+(step if i>=4 else 0.),300.,15.),
                .6,(40.+t,0.,0.)) for i,t in enumerate(times)]


def event(sign=1):
    first = dict(estimate=sign*22.,speed=50.,z=5.5,scatter=.8,strength=.4,before=4,after=3)
    updates = [dict(estimate_m=sign*(22.+i),sigma_m=4.,n=7+i) for i in range(3)]
    return dict(first=first,updates=updates,early=False,verified=True)


class TestTrackRevision(unittest.TestCase):
    def test_fixed_step_acceleration_and_epoch_origin(self):
        for step in (0.,-16.,50.):
            x,s = refit(trajectory(step,1.e6),4)
            self.assertAlmostEqual(x,step,places=6)
            self.assertGreater(s,0.)
            self.assertAlmostEqual(s,refit(trajectory(-step),4)[1])

    def test_guard_motion(self):
        track = trajectory(25.)
        with self.assertRaises(ValueError):
            refit(track,2)
        for update in (dict(t=14.),dict(t=7.4),dict(speed=(0.,40.,0.)),dict(speed=(3.,0.,0.))):
            self.assertIsNone(refit(track[:-1]+[replace(track[-1],**update)],4))
        with self.assertRaises(ValueError):
            refit(track[:-1]+[replace(track[-1],t=float('nan'))],4)

    def test_at_retains_first_even_with_simultaneous_reports(self):
        agent = TrackRevision()
        with self.assertRaises(ValueError):
            agent.at(0.)
        agent.initial = dict(decision=10.)
        for i,t in enumerate((10.,10.,11.5,11.5001,13.6)):
            agent.record(t,i,1.)
        self.assertEqual([agent.at(h)['estimate_m'] for h in HORIZONS],[0,2,3])

    def test_mirror_and_clock_units(self):
        spec = load()
        ab = [event(s) for s in (1,-1)]
        for method in POINTS:
            x,y = [centre(e['first'],e['updates'][2],method,spec['coef']) for e in ab]
            self.assertAlmostEqual(x,-y)
            self.assertLessEqual(abs(x-24.),4.)
        first,u = ab[0]['first'],ab[0]['updates'][0]
        self.assertAlmostEqual(tolerance(first,u,spec),(22.-4.*spec['q']['raw'])/50.)
        self.assertEqual(interval(first,u,'raw','clock_budget',spec)['direction'],0)
        self.assertEqual(interval(first,u,'raw','calibrated',spec)['direction'],1)

    def test_calibration_worst_over_triplet_and_updates(self):
        spec = load()
        r = dict(role='test',size=22.,arms={'0':None,'1':event(),'-1':event(-1)})
        with self.assertRaises(ValueError):
            train([r])
        with self.assertRaises(ValueError):
            calibrate([r],spec['coef'])
        self.assertEqual(worst(r,'raw',[]),.5)
        r['arms']['1']['early'] = True
        self.assertEqual(response_truth(r,'1',r['arms']['1']),0.)
        self.assertEqual(worst(r,'raw',[]),6.)
        r['arms']['-1']['verified'] = False
        self.assertTrue(math.isinf(worst(r,'raw',[])))
        self.assertIsNone(worst(dict(arms={'0':None}),'raw',[]))

    def test_stream_prefix_is_immutable_and_no_drain_at_eof(self):
        events = list(tape('diamond','combined'))
        rows = list(Review('DEMO').run(events))
        self.assertEqual([r['horizon_s'] for r in rows],list(HORIZONS))
        early = [e for e in events if e['arrival_s']<=rows[0]['emitted_s']]
        self.assertEqual(list(Review('DEMO').run(early)),rows[:1])
        self.assertGreater(rows[-1]['samples'],rows[0]['samples'])
        for r in rows:
            deadline = r['first_decision_s']+r['horizon_s']
            self.assertLessEqual(r['sample_available_s'],deadline)
            self.assertGreaterEqual(r['emitted_s'],deadline)
            self.assertAlmostEqual(r['initial_m'],-24.295,places=3)
            self.assertEqual(r['intervals']['clock_budget']['direction'],0)

    def test_hidden_timing_only_and_missing_camera(self):
        self.assertFalse(list(Review('DEMO').run(tape('diamond','hidden'))))
        no_frames = (e for e in tape('diamond','combined') if e['kind']!='frame')
        self.assertFalse(list(Review('DEMO').run(no_frames)))
