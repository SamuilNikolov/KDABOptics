"""Synthetic audit checks. No video, model, or experiment files required."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

import numpy as np

from .paint_limits import (MARGINS, WIDTHS, abstention, band, exposures, margin,
                           summarize, validate_counts)
from .recordings import MODELS
from .paint_response import contrast
from .material_trials import COATS


def observation(track, x, label='DA42'):
    return dict(track=track, center_px=[x, 10.], width_px=120., anchor_px=[3., 4.],
                ray_enu=[1., 0., 0.], type_method='silhouette', visual_model=label,
                candidate='DA42', model_scores=dict(zip(MODELS, [0., .625, .375, 0., 0.])))


class PaintLimits(unittest.TestCase):
    def setUp(self):
        clock = np.arange(540) / 30
        self.rec = SimpleNamespace(scene=clock, lenses={0: SimpleNamespace(eye=np.zeros(3))})
        self.truth = dict(visible=np.ones(540, bool), state=np.tile([1., 0., 0.], (540, 1)),
                          center=np.tile([10., 10.], (540, 1)), size=np.tile([100., 20.], (540, 1)),
                          anchor=np.zeros((540, 2)))
        self.frames = [dict(frame=i, t=t, observations=[]) for i, t in enumerate(clock)]
        self.ticks = [dict(frame=str(i), tick=str(t), scene_s=str(t), found='False', prediction='')
                      for i, t in enumerate(clock)]
        self.frames[0]['observations'] = [observation(9, 30.), observation(3, 12.)]
        self.frames[1]['observations'] = [dict(observation(3, 11., None), startup_withheld=True)]
        self.frames[2]['observations'] = [dict(observation(3, 10., None), candidate=None,
                                               model_scores=dict.fromkeys(MODELS, 0.))]
        for row in self.ticks[:3]:
            row['found'] = 'True'
        self.ticks[0]['prediction'] = 'DA42'

    def sample(self):
        return exposures(self.rec, self.frames, self.ticks, self.truth, 'DA62', 0)

    def test_exact_track_and_unmodified_outputs(self):
        original = deepcopy(self.frames)
        rows = list(self.sample())
        self.assertEqual(self.frames, original)
        self.assertEqual(rows[0]['track'], 3)
        self.assertEqual(rows[0]['twin_gap'], -.25)
        self.assertIsNone(rows[2]['twin_gap'])
        self.assertEqual(rows[0]['outcome'], 'wrong')
        self.assertEqual(rows[0]['center_fraction'], .02)
        self.assertEqual(rows[0]['anchor_px'], 5.)
        self.assertEqual(rows[0]['angle_deg'], 0.)
        self.assertEqual(rows[1]['reason'], 'startup_withheld')
        self.assertEqual(rows[1]['prediction'], '')
        self.assertEqual(rows[2]['reason'], 'no_candidate')
        self.assertIsNone(rows[2]['margin'])
        self.assertEqual(rows[3]['width_band'], 'missed')
        self.assertEqual(rows[3]['projected_band'], '[90,120)')
        result = summarize(rows, 'DA62')
        self.assertEqual(result['missed'], 537)
        self.assertEqual(result['abstained'], 2)
        self.assertEqual(result['withheld_candidate_wrong'], 1)
        self.assertEqual(result['withheld_no_candidate'], 1)
        self.assertEqual(result['margin_n'], 2)
        self.assertEqual(result['margin_p50'], .25)
        self.assertEqual(result['center_px_n'], 3)
        self.assertEqual(result['projected_px_n'], 540)
        saved = dict(visible=540, timed_frames=540, found=3, answered=1, correct=0)
        validate_counts(result, saved)
        with self.assertRaisesRegex(ValueError, 'answered'):
            validate_counts(result, dict(saved, answered=2))

    def test_no_assumed_reasons_or_zero_errors(self):
        o = observation(1, 2., None)
        self.assertEqual(abstention(o, 10), 'unknown')
        o.update(clutter_check='overlap', independent_hits=3)
        self.assertEqual(abstention(o, 10), 'clutter_overlap+below_confirmations')
        missed = summarize([dict(outcome='missed', projected_px=100.)], 'DA62')
        self.assertIsNone(missed['angle_deg_p95'])
        self.assertIsNone(missed['margin_p50'])

    def test_duplicate_track_and_tick_disagreement(self):
        self.frames[0]['observations'][0]['track'] = 3
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            next(self.sample())
        self.ticks[0]['prediction'] = 'DA62'
        with self.assertRaisesRegex(ValueError, 'disagree'):
            next(self.sample())

    def test_bin_edges_and_invalid_scores(self):
        self.assertEqual(band(90, WIDTHS), '[90,120)')
        self.assertEqual(band(.18, MARGINS), '[0.18,0.3)')
        self.assertEqual(band(240, WIDTHS), '[240,inf)')
        with self.assertRaisesRegex(ValueError, 'candidate'):
            margin(dict(observation(1, 2.), candidate='DA62'))
        o = observation(1, 2.)
        o['model_scores']['DA62'] = np.nan
        with self.assertRaises(ValueError):
            margin(o)


class PaintResponse(unittest.TestCase):
    def setUp(self):
        self.data = {coat:[dict(frame=i,tick=i/30,projected_px=150.,width_px=165.,
                                twin_gap=.6,outcome='correct',rechecked=False)
                           for i in range(4)] for coat in COATS}

    def test_shared_frames_and_conditional_counts(self):
        self.data['repeat'][3].update(outcome='abstained')
        self.data['red'][2].update(outcome='missed',twin_gap=None)
        self.data['white'][1]['rechecked'] = True
        self.data['blue'][0].update(twin_gap=-.2,outcome='abstained',width_px=180.)
        rows = {r['coat']:r for r in contrast(self.data)}
        blue = rows['blue']
        self.assertEqual(blue['both_controls_correct'],3)
        self.assertEqual(blue['conditional_abstained'],1)
        self.assertEqual(rows['red']['conditional_missed'],1)
        self.assertEqual(blue['common_n'],3)
        self.assertEqual(blue['common_other_leads'],1)
        self.assertEqual(blue['common_shift50'],0.)
        self.assertEqual(blue['direct_n'],2)
        self.assertEqual(blue['direct_shift50'],-.4)
        self.assertEqual(blue['direct_width_shift_pct50'],5.)

    def test_empty_intersection_and_mismatched_controls(self):
        for row in self.data['stock']:
            row.update(outcome='missed',twin_gap=None)
        self.assertIsNone(next(contrast(self.data))['common_gap50'])
        self.data['repeat'][0]['tick'] += .01
        with self.assertRaises(ValueError):
            list(contrast(self.data))
        del self.data['repeat']
        with self.assertRaises(ValueError):
            list(contrast(self.data))
