"""Independent final selection cannot mix aircraft labels, poses or clocks."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

from .motion_vote import select,screen,interior


def obs(candidate='DA42',confirmed=True):
    return dict(track=2,candidate=candidate,visual_model=candidate if confirmed else None,
                model=candidate if confirmed else None,type_method='silhouette',
                model_scores={candidate:.91,'C172P':.09},metric={'approx_msl_m':10.} if confirmed else None,
                attitude={'roll':5.} if confirmed else None,ray_enu=[1.,0.,0.],center_px=[60.,50.],
                anchor_px=[61.,50.],width_px=40.,height_px=15.)


class VoteTests(unittest.TestCase):
    def test_interior_only_limits_fallback(self):
        lens = SimpleNamespace(w=120,h=100)
        a,b = obs(confirmed=False),obs()
        self.assertTrue(interior(a,b,lens)['residual_fallback'])
        b['center_px'] = [25.,50.]
        self.assertIs(interior(a,b,lens),a)
        self.assertIs(interior(b,b,lens),b)

    def test_complete_observation(self):
        a,b = obs(confirmed=False),obs()
        r = select(a,b)
        self.assertTrue(r['residual_fallback'])
        self.assertEqual(r['visual_model'],'DA42')
        self.assertEqual(r['attitude'],b['attitude'])
        self.assertNotIn('residual_fallback',b)
        self.assertIsNone(select(a,obs('DA62'))['visual_model'])
        self.assertIs(select(b,obs()),b)
        with self.assertRaises(ValueError):
            select(b,dict(a,track=3))

    def test_disagreement_suppresses_dependents(self):
        a,b = obs('DA42'),obs('DA62')
        self.assertIs(select(a,b),a)
        r = select(a,b,True)
        for key in ('visual_model','metric','attitude','family','model'):
            self.assertIsNone(r[key])
        self.assertTrue(r['residual_conflict'])
        self.assertEqual(r['ray_enu'],a['ray_enu'])

    def test_gate_and_clock(self):
        a = [dict(frame=0,t=0.,observations=[obs(confirmed=False)])]
        b = [dict(frame=0,t=0.,observations=[obs()])]
        lens = SimpleNamespace(w=120,h=100)
        original = deepcopy((a,b))
        self.assertEqual(screen(a,b,lens)[0,2]['fallback'],('DA42',True))
        self.assertEqual((a,b),original)
        b[0]['observations'][0]['metric']['approx_msl_m'] = -5.
        self.assertEqual(screen(a,b,lens)[0,2]['fallback'],(None,False))
        b[0]['t'] = 1.
        with self.assertRaises(ValueError):
            screen(a,b,lens)
