"""Causal low-margin policy diagnostics with synthetic model outputs."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from optics import lens_from_record
from .infer import Box
from .recordings import read
from .recheck import SustainedMargin
from .run import Analyzer

from .sustained_margin import screen,changes,verify_replay,MODELS


def series():
    frames = []
    for i in range(100):
        strong = i<5
        o = dict(track=1,candidate='DA42',visual_model='DA42' if strong else None,
                 width_px=100.,clutter_check=None,rechecked=False,startup_withheld=False,
                 model_scores=dict(zip(MODELS,[.03,.65 if strong else .52,.25 if strong else .38,.04,.03])))
        frames.append(dict(t=i/30,observations=[o]))
    return frames


class SustainedTests(unittest.TestCase):
    def test_live_eligibility_and_resets(self):
        gate = SustainedMargin()
        frames = series()
        for i,r in enumerate(frames):
            t = r['t']
            gate.prune(t)
            self.assertIsNone(gate.eligible(1,t,True))
            self.assertEqual(gate.eligible(1,t,False),'DA42' if i>=90 else None)
            o = r['observations'][0]
            if i>=90:
                o.update(visual_model='DA42',sustained=True)
            _,_,strong = gate.step(o,t,1.)
            self.assertEqual(strong,min(i+1,5))
        gate.prune(4.)
        self.assertFalse(gate.state)
        with self.assertRaisesRegex(ValueError,'require retention'):
            Analyzer({},sustain=True)

    def test_analyzer_matches_screen_on_every_frame(self):
        lens = lens_from_record(read(Path(__file__).with_name('micaplex_8deg.json')),0,True)
        images = {0:np.zeros((lens.h,lens.w),dtype=np.uint8)}
        def playback(enable):
            with patch('airwatch.run.Shape') as constructor:
                engine = Analyzer({0:lens},history_s=6.,clutter_check=True,startup_margin=True,
                                  retain=True,sustain=enable)
                constructor.return_value.outline = True
            engine.search.planes = None
            frames = []
            for i in range(127):
                center = np.array([420.+i,335.])
                box = Box(center,center,100.,30.,np.array([0.,1.,0.,0.,0.]),np.zeros(3))
                engine.search.detect = lambda image,t:[box]
                top = .94 if i<20 else .56
                if i==118:
                    top = .44
                engine.shape.step.return_value = np.array([0.,top,1-top,0.,0.]),10
                frames.append(dict(frame=i,t=i/30,observations=engine.step(images,i/30)))
            return frames
        old,new = playback(False),playback(True)
        checked,added = verify_replay(old,new,screen(old,1.))
        self.assertEqual(checked,125)
        self.assertGreater(added,10)
        self.assertIsNotNone(new[110]['observations'][0]['metric'])
        self.assertTrue(new[110]['observations'][0]['sustained'])
        self.assertIsNone(new[118]['observations'][0]['visual_model'])
        self.assertIsNone(new[-1]['observations'][0]['visual_model'])
        new[110]['observations'][0].pop('sustained')
        with self.assertRaisesRegex(ValueError,'sustained decision'):
            verify_replay(old,new,screen(old,1.))

    def test_hold_and_count_only_existing_strong_answers(self):
        frames = series()
        original = deepcopy(frames)
        out = list(screen(frames,1.))
        self.assertEqual(frames,original)
        self.assertEqual(out[-1][1][2],5)
        obs = {(i,1):r[1] for i,r in enumerate(out)}
        scored = changes(obs,{k:('DA62','target') for k in obs})
        self.assertEqual(scored[3.,5,'target_wrong'],10)
        self.assertEqual(scored[1.5,5,'target_wrong'],55)
        self.assertEqual(scored[5.,5,'target_wrong'],0)
        self.assertEqual(list(screen(frames[:66],1.)),out[:66])
        frames[0]['observations'][0]['retained'] = True
        self.assertEqual(list(screen(frames,1.))[-1][1][2],4)

    def test_candidate_clutter_and_expiration(self):
        for update in [dict(candidate=None),dict(clutter_check='overlap'),dict(width_px=34.),
                       dict(candidate='DA62',model_scores=dict(zip(MODELS,[.03,.38,.52,.04,.03])))]:
            frames = series()
            frames[50]['observations'][0].update(update)
            self.assertEqual(list(screen(frames,1.))[-1][1][2],0)
        frames = series()
        del frames[45:51]
        self.assertEqual(list(screen(frames,1.))[-1][1][2],0)

    def test_rechecks_and_scoring_errors(self):
        frames = series()
        frames[-1]['observations'][0].update(rechecked=True)
        self.assertIsNone(list(screen(frames,1.))[-1][1])
        frames[-1]['observations'] *= 2
        with self.assertRaisesRegex(ValueError,'duplicate'):
            list(screen(frames,1.))
        with self.assertRaisesRegex(ValueError,'unmatched'):
            changes({},{0:('','unexplained')})
        counts = changes({0:('DA62',4.,5)},{0:('','unexplained')})
        self.assertEqual(counts[3.,5,'unexplained_call'],1)
