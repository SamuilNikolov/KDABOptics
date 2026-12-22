"""Offline checks for the optional early decision filter."""
import unittest

from .decision_age import screen,verify_replay
from .recordings import MODELS
from .recheck import StartupMargin,early_margin


def observation(ident,label='DA42',top=.65):
    scores = dict.fromkeys(MODELS,0.)
    scores.update(DA42=top,DA62=1-top)
    return dict(track=ident,visual_model=label,model=label,model_scores=scores,
                metric={'range_m':200},attitude={},size_range_m=200,ray_enu=[1.,0.,0.])


class StartupTests(unittest.TestCase):
    def test_live_and_replay(self):
        gate = StartupMargin()
        frames = []
        expected = []
        for t,tracks in [(0.,[1]),(.5,[1,2]),(1.,[1,2]),(1.5,[1,2])]:
            obs = [observation(i) for i in tracks]
            frames.append(dict(t=t,observations=[dict(o) for o in obs]))
            gate.step(obs,t,tracks)
            expected.append({o['track']:o['visual_model'] or '' for o in obs})
            for o in obs:
                if o['startup_withheld']:
                    self.assertIsNone(o['metric'])
                    self.assertIsNone(o['attitude'])
                    self.assertNotIn('size_range_m',o)
                    self.assertEqual(o['ray_enu'],[1.,0.,0.])
        actual = [{k:v['ramp'] for k,v in f.items()} for f in screen(frames)]
        self.assertEqual(expected,actual)
        self.assertEqual(actual[2],{1:'DA42',2:''})
        gate.step([],2.,[])
        self.assertFalse(gate.starts)

    def test_never_upgrades(self):
        gate = StartupMargin()
        a,b = observation(1,top=.9),observation(2,None,.95)
        gate.step([a,b],1.,[1,2])
        self.assertEqual(a['visual_model'],'DA42')
        self.assertIsNone(b['visual_model'])
        self.assertFalse(b['startup_withheld'])
        self.assertFalse(early_margin({'a':.6,'b':.4},0.))
        self.assertTrue(early_margin({'a':.6,'b':.4},1.5))

    def test_verify_all_tracks(self):
        source = dict(observation(1),center_px=[30.,21.],width_px=90.)
        changed = source.copy()
        StartupMargin().step([changed],0.,[1])
        frames = [dict(frame=0,t=0.,observations=[source])]
        result = [dict(frame=0,t=0.,observations=[changed])]
        self.assertEqual(verify_replay(frames,result,screen(frames)),1)
        changed['center_px'] = [31.,21.]
        with self.assertRaisesRegex(ValueError,'evidence'):
            verify_replay(frames,result,screen(frames))
        with self.assertRaises(ValueError):
            verify_replay(frames,[],screen(frames))

    def test_rejects_invalid_history(self):
        frame = dict(t=0.,observations=[observation(1)])
        with self.assertRaises(ValueError):
            list(screen([frame,frame]))
        with self.assertRaises(ValueError):
            list(screen([dict(t=1.,observations=[observation(1),observation(1)])]))
        with self.assertRaises(ValueError):
            list(screen([dict(t=1.,observations=[observation(1,'DA62')])]))
