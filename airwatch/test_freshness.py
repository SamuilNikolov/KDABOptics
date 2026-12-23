from math import hypot
import unittest
from sitegeo import llh
from .freshness import Camera, Fix, Monitor, Stream, decode, forecast


def frame(t, speed=30, key=1, epoch=0):
    x = speed*t
    n = hypot(x,1000.)
    return dict(t=t,epoch=epoch,observations=[
        dict(track=key,ray_enu=[x/n,1000/n,0.],eye_enu=[0.,0.,0.])])


def report(t, x, delay=.3, **extra):
    lon,lat,h = llh([x,1000,0]).tolist()
    return dict(kind='report',arrival_s=t+delay,data=dict(
        t=t,id='A',lon=lon,lat=lat,h=h,**extra))


def stream(reports, speed=30, end=9):
    events = [dict(kind='frame',data=frame(i/30,speed),arrival_s=i/30+.01)
              for i in range(end*30)]
    events.extend(reports)
    events.extend(dict(kind='tick',arrival_s=i/10) for i in range(end*10+1))
    return sorted(events,key=lambda e:e['arrival_s'])


class FreshnessTests(unittest.TestCase):
    def test_delay_and_reuse(self):
        reader = Stream('A')
        events = stream([report(i,30*i,delay=1.1) for i in range(1,7)] +
                        [report(5.5,150,delay=.8,position_t=5)])
        rows = list(reader.run(events))
        self.assertEqual(len(rows),6)
        self.assertFalse(any(r['alert'] for r in rows))
        self.assertTrue(all(abs(r['right_up_m'][0])<.01 for r in rows))
        self.assertEqual(reader.counts['old_or_repeat'],1)

    def test_hidden_age_or_shift(self):
        for offset,alarm in [(0.,False),(-25.,True)]:
            events = stream([report(i,30*i if i<4 else 30*(i-.5)+offset) for i in range(1,7)])
            rows = list(Stream('A').run(events))
            self.assertEqual(rows[-1]['alert'],alarm)
            self.assertEqual(rows[-1]['status'],'discrepancy' if alarm else 'age_compatible')
            self.assertFalse(rows[3]['alert'])
            if alarm:
                self.assertEqual(rows[4]['prior_vote_s'],4.)

    def test_missing_duplicate_stale_and_conflict(self):
        reader = Stream('A')
        events = stream([report(1,30),report(1,30),report(1,37),report(4,120,delay=4),
                         report(3,90,age_uncertainty_s=2.5)])
        rows = list(reader.run(events))
        self.assertEqual([r['status'] for r in rows],['no_fix','stale'])
        for k in ('duplicate','conflict','too_late'):
            self.assertEqual(reader.counts[k],1)

    def test_ambiguous_and_discontinuous(self):
        camera = Camera()
        for i in range(60):
            f = frame(i/30)
            f['observations'].extend(frame(i/30,key=2)['observations'])
            camera.add(f,i/30)
        m = Monitor()
        self.assertEqual(m.push(Fix(1,1,(30.,1000.,0.),.6),camera,1.2)['status'],'ambiguous')
        for i in range(60,65):
            camera.add(frame(i/30,epoch=8),i/30)
        self.assertFalse(camera.compare((60.,1000.,0.),2.,.6))
        self.assertFalse(camera.compare((60.,1000.,0.),3.,.6))

    def test_prediction_is_separate(self):
        f = Fix(2.,2.1,(0.,0.,0.),.1,(20.,0.,0.))
        prior = Fix(1.,1.1,(0.,0.,0.),.1,(18.,0.,0.))
        self.assertEqual(forecast(f,prior,3.)['enu_m'][0],21.)
        self.assertGreater(forecast(f,prior,3.)['extra_allowance_m'],forecast(f,prior,2.1)['extra_allowance_m'])
        self.assertIsNone(forecast(f,prior,6.))
        self.assertIsNone(forecast(Fix(1.,1.,(0.,0.,0.),0.),prior,1.1))

    def test_invalid_time_and_no_implicit_flush(self):
        for fields in (dict(position_t=2.),dict(age_uncertainty_s=-1.)):
            with self.assertRaises(ValueError):
                decode(report(1,30,**fields)['data'],1.3,.6)
        r = Stream('A')
        self.assertFalse(list(r.run([report(1,30)])))
        self.assertEqual(len(r.pending),1)
        with self.assertRaises(ValueError):
            list(r.run([report(0,30)]))

    def test_only_continuous_track_survives_report_gap(self):
        reports = [report(i,30*i+(25 if i>=6 else 0)) for i in (1,2,3,6,7)]
        events = stream(reports)
        safe = list(Stream('A').run(events))
        self.assertTrue(safe[-2]['continued_after_gap'])
        self.assertFalse(safe[-2]['alert'])
        self.assertTrue(safe[-1]['alert'])
        self.assertEqual(safe[-1]['prior_vote_s'],6.)
        lost = [e for e in events if e['kind']!='frame' or not 4.<e['arrival_s']<5.]
        self.assertFalse(any(r['alert'] for r in Stream('A').run(lost)))

    def test_silence_and_repeated_payload(self):
        reader = Stream('A')
        data = stream([report(i,30) for i in (1,2,3)])
        rows = list(reader.run(data))
        self.assertEqual(rows[-1]['status'],'unchanged_fix')
        self.assertEqual(reader.health(),'stale')

    def test_overlapping_competing_candidate(self):
        reports = [report(i,30*i+(25 if i>=4 else 0)) for i in range(1,7)]
        events = stream(reports)
        for e in events:
            if e['kind']=='frame' and e['data']['t']>3.1:
                f = e['data']
                f['observations'].append(frame(f['t']+25/30,key=2)['observations'][0])
        r = list(Stream('A').run(events))
        self.assertEqual(r[3]['status'],'ambiguous')
        self.assertFalse(any(x['alert'] for x in r))
