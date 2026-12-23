from copy import deepcopy
import unittest

import numpy as np
from sitegeo import llh

from . import attitude_weather as sim
from .receiver import Receiver
from .test_receiver import values
from .test_pose_campaign import fixture


class WeatherAttitudeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fleet,cls.clip = fixture()
        for f in cls.clip['optical']:
            f['t'] = float(f['t'])
            o = f['observations'][0]
            o['attitude'] = {k:float(v) for k,v in o['attitude'].items()}
        cls.spec = dict(seed=93,clip='example')
        cls.rows = sim.evaluate(cls.fleet,cls.clip,93)

    def test_untouched_position_history(self):
        x,normal,aged = sim.state(self.fleet,self.clip,93)
        early = x[0]<7.
        np.testing.assert_array_equal(normal[early],aged[early])
        clean = np.array(sim.reports(x,'nominal',-1).points['A'])
        for c in sim.CONDITIONS:
            p = np.array(sim.reports(x,c,-1).points['A'])
            np.testing.assert_array_equal(p[early],clean[early])
            if c in ('up25','side25'):
                np.testing.assert_allclose(np.linalg.norm((p-clean)[~early],axis=1),25.,atol=1.e-6)
            if c=='up25':
                np.testing.assert_allclose((p-clean)[~early,2],-25.,atol=1.e-6)

    def test_full_inventory_and_damage(self):
        self.assertEqual(len(self.rows),192)
        self.assertEqual(len(dict(sim.clips())),24)
        sim.validate(self.spec,self.rows)
        for k,v in [('verified_mask',-1),('early',not self.rows[0]['early']),('verified_votes',46),
                    ('alert_index',46),('provisional',True)]:
            rows = deepcopy(self.rows)
            rows[0][k] = v
            with self.assertRaises(ValueError):
                sim.validate(self.spec,rows)

    def test_actual_receiver_matches_report_epochs(self):
        x,_,angles = sim.state(self.fleet,self.clip,93)
        angles[x[0]>=7.] -= [10.,6.,5.]
        feed = sim.reports(x,'delay',-1)
        frames = self.clip['optical']
        events = [dict(kind='frame',arrival_s=f['t'],data=f) for f in frames]
        for t,p,a in zip(x[1],feed.points['A'],angles,strict=True):
            lon,lat,h = llh(p)
            row = dict(id='A',t=float(t),lon=float(lon),lat=float(lat),h=float(h),
                       **dict(zip(sim.ANGLES,map(float,a))))
            events.append(dict(kind='report',arrival_s=float(t),data=row))
        events.sort(key=lambda e:e['arrival_s'])
        events.append(dict(kind='tick',arrival_s=400.))
        poses = [r['pose'].get('estimates',{}) for r in values(Receiver('A',pose=True).run(events),'reports')]
        links = list(sim.matches(frames,feed))
        self.assertEqual(len(poses),80)
        for name,records in sim.observe(x[1],links,angles):
            self.assertGreater(len(records),60)
            self.assertEqual(sum(len(row.get(name,{})) for row in poses),len(records))
            for r in records:
                out = poses[r['last']][name][r['method']]
                self.assertAlmostEqual(out['value'],r['value'])
                self.assertEqual(out['first_s'],x[1][r['first']])
