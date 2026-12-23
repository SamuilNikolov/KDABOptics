import json
import unittest

from .pose_stream import Monitor
from .receiver import Receiver
from .test_rate_stream import inputs
from .test_receiver import values
from .replay_check import SAMPLES
from .arrival import lines


class PoseStreamTests(unittest.TestCase):
    def test_optional_equivalence(self):
        for file,target in [('squall','S04'),('heavy','A')]:
            with (SAMPLES/(file+'.jsonl')).open(encoding='utf8') as f:
                events = list(lines(f))
            before = list(Receiver(target,motion_fit=True).run(events))
            after = list(Receiver(target,motion_fit=True,pose=True).run(events))
            json.dumps(after,allow_nan=False)
            rows = [r.pop('pose') for r in values(after,'reports')]
            self.assertEqual(after,before)
            fields = {k for row in rows for k in row.get('estimates',{})}
            self.assertIn('height_m',fields)
            self.assertEqual('heading_deg' in fields,file=='squall')

    def test_angular_change_partial_observation_and_track_not_heading(self):
        events = inputs()
        for e in events:
            data = e['data']
            if e['kind']=='report':
                del data['velocity_enu_mps']
                data.update(heading_deg=358. if data['t']<5. else 9.,pitch_deg=10.,track_deg=270.,
                            ground_speed_mps=35.,vertical_speed_mps=0.)
            else:
                data['observations'][0]['attitude'] = dict(heading_deg=358.,roll_deg=14.)
        rows = values(Receiver('A',pose=True).run(events),'reports')
        m = rows[29]['pose']['estimates']
        self.assertEqual(set(m),{'heading_deg'})
        x = m['heading_deg']['change']
        self.assertEqual(x['value'],11.)
        self.assertEqual(x['crossed'],[5.,10.])
        self.assertEqual(x['links'],dict(samples=15,unique=15,history_only=0,other=0))
        self.assertEqual((x['first_s'],x['last_s']),(3.,5.8))
        for e in events:
            if e['kind']=='report':
                del e['data']['heading_deg']
        rows = values(Receiver('A',pose=True).run(events),'reports')
        self.assertTrue(all(r['pose']['status'] in ('no_link','no_common_fields') for r in rows))

    def test_independent_resets_and_bounded_history(self):
        tracker = Monitor()
        def update(i,model='DA42',support='unique',eye=0,method='frontal_span'):
            obs = dict(track=2,eye_enu=(0.,0.,eye))
            r = dict(t=i/5,link_sequence=1,support=support,
                residual=dict(supplemental=dict(pitch_deg=3.),visual_model=model,
                conditional=dict(range_m=10.,ellipsoid_height_m=-11.,method=method)))
            return tracker.push(r,obs)
        for i in range(30):
            update(i)
        r = update(30,'DA62','history_only')
        self.assertEqual(list(r['estimates']),['pitch_deg'])
        self.assertEqual(r['estimates']['pitch_deg']['level']['links']['history_only'],1)
        self.assertEqual(len(tracker.times),15)
        self.assertEqual(update(31,eye=1)['status'],'insufficient_support')
        for i in range(32,43):
            r = update(i,method='runway')
        self.assertEqual(list(r['estimates']),['pitch_deg'])
        self.assertEqual(update(43,support='competing')['status'],'no_link')
        self.assertEqual(update(44)['status'],'insufficient_support')
