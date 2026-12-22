"""Geometric fleet denominators and matched directional precision."""
from pathlib import Path
from types import SimpleNamespace
import unittest

import numpy as np

from .weather_fleet import measure,summary,verify_clock
from .recordings import MODELS


def trial():
    rec = SimpleNamespace(path=Path('WX_Heavy_landing/test'),scene=[0.,.1,.1,.2],
                          lenses={0:SimpleNamespace(eye=np.array([20.,1.,0.]))})
    def truth(x):
        return dict(center=np.tile([x,3.],(4,1)),size=np.tile([50.,12.],(4,1)),
                    state=np.tile([30.,1.,0.],(4,1)),visible=np.ones(4,bool),partial=np.ones(4,bool))
    gt = {k:truth(80. if k=='DA42' else 150.) for k in MODELS}
    for k in MODELS:
        if k not in ('DA42','DA62'):
            gt[k]['visible'][:] = False
    scene = rec,'DA42',gt
    def obs(track,x,name):
        return dict(track=track,center_px=[x,3.],width_px=48.,model=name,visual_model=name,
                    ray_enu=[.5,3**.5/2,0.])
    frames = [dict(frame=i,t=rec.scene[i],observations=[]) for i in (0,1,3)]
    frames[0]['observations'] = [obs(1,80.,'DA42'),obs(2,148.,'DA42')]
    frames[2]['observations'] = [obs(1,81.,None)]
    return scene,frames


class FleetTests(unittest.TestCase):
    def test_includes_unlocalized_and_withheld(self):
        scene,frames = trial()
        report,values = measure(scene,frames)
        self.assertEqual(report['secondary_correct'],0)
        self.assertEqual(len(values),6)
        self.assertEqual(values[0,'DA42'][0],'correct')
        self.assertEqual(values[0,'DA62'][0],'wrong')
        self.assertEqual(values[3,'DA42'][0],'abstain')
        self.assertAlmostEqual(values[3,'DA42'][1],60.)
        self.assertTrue(np.isnan(values[3,'DA62'][1]))
        self.assertEqual(values[3,'DA62'][0],'miss')

    def test_reject_clock_or_observation_corruption(self):
        scene,frames = trial()
        verify_clock(scene[0].scene,frames)
        with self.assertRaises(ValueError):
            verify_clock(scene[0].scene,frames[1:])
        with self.assertRaises(ValueError):
            verify_clock([0.,.11,.11,.2],frames)
        obs = frames[0]['observations']
        obs[0]['track'] = 2
        with self.assertRaises(ValueError):
            measure(scene,frames)
        obs[0]['track'] = 1
        obs[0]['ray_enu'] = [1.,2.,3.]
        with self.assertRaises(ValueError):
            measure(scene,frames)

    def test_common_denominator(self):
        a,b = summary([[('miss',np.nan),('abstain',.5),('wrong',.2)],
                       [('correct',.06),('miss',np.nan),('correct',.1)]])
        self.assertEqual((a['projected'],a['found'],a['paired']),(3,2,1))
        self.assertEqual((a['paired_deg95'],b['paired_deg95']),(.2,.1))
        self.assertEqual((a['missed'],a['abstained'],a['wrong'],b['correct']),(1,1,1,2))
        with self.assertRaises(ValueError):
            list(summary([[('miss',0.)]]))
        with self.assertRaises(ValueError):
            list(summary([[('correct',.2)],[]]))

    def test_all_missed(self):
        row, = summary([[('miss',np.nan)]])
        self.assertIsNone(row['paired_deg95'])
        self.assertEqual(row['missed'],1)
