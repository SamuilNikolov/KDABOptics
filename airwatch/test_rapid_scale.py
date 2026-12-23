import unittest

import numpy as np

from .check_rapid import controls
from .gap_evidence import Packet
from .rapid_report import controls as summarize
from .rapid_scale import METHODS, Rapid, RecentScatter, project


def packet(i, shift=0., epoch=1):
    obs = dict(eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.],track=1)
    return Packet(i/5.,i/5.,np.array([shift,1000.,0.]),observation=obs,epoch=epoch)


class RapidTests(unittest.TestCase):
    def test_step_vs_roughness(self):
        scale = RecentScatter()
        for i in range(45):
            a = scale.push(packet(i,100. if i>=32 else 0.))
            if i>=30:
                self.assertEqual(a['peak'],1.)
        for i in range(45,55):
            b = scale.push(packet(i,100.+10*(-1)**i))
        self.assertEqual(b['fast'],4.)
        self.assertEqual(b['peak'],4.)
        with self.assertRaises(ValueError):
            scale.push(packet(54))

    def test_track_reset_and_nesting(self):
        engine = Rapid()
        for i in range(35):
            p = packet(i,25. if i>=30 else 0.)
            r = engine.push(p)
            if r is None:
                continue
            x = r['factors']
            self.assertTrue(max(x['fast'],x['sustained'])<=x['peak']<=x['buffered']<=4.)
            self.assertEqual(project(p,r,'peak')['status'],'measured')
        self.assertIsNotNone(x['roughness'])
        self.assertIsNone(engine.push(packet(35,epoch=2)))
        self.assertEqual(len(engine.scale.samples),1)
        self.assertFalse(any(engine.votes.values()))
        self.assertIsNone(engine.push(Packet(7.2,7.2,None)))
        self.assertFalse(engine.scale.samples)

    def test_rebuild_and_tamper(self):
        data = [dict(actor='A',seed=0,condition='switch',policy=k,packets=400,
                     opportunities=395,measured=395,active=4,episodes=2,clusters=1) for k in METHODS]
        panel = list(summarize(data))
        self.assertEqual(controls(data,panel,data[:2]),6)
        panel[0]['episodes_per_hour'] = 0.
        with self.assertRaises(ValueError):
            controls(data,panel,data[:2])
