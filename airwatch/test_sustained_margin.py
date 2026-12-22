"""Causal low-margin policy diagnostics with synthetic model outputs."""
from copy import deepcopy
import unittest

from .sustained_margin import screen,changes,MODELS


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
