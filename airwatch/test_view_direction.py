"""Reconcile joint changes with the published single-direction projections."""
from collections import Counter
import csv
from math import hypot
from pathlib import Path
import unittest

import numpy as np

from .view_direction import STATES, TIMING, TREATMENTS, calculate, classify, summarize, transitions
from .view_geometry import CASES, PATHS, SEED_OFFSET, check, geometry, noise, trial


ROOT = Path(__file__).resolve().parents[1]/'docs/metrics'


class Direction(unittest.TestCase):
    def test_gain_partition(self):
        # All four ways of gaining a forward warning and one reverse transition.
        near = np.array([2, 2, 0, 0, 3]).reshape(5, 1, 1)
        oblique = np.array([3, 1, 1, 3, 2]).reshape(5, 1, 1)
        keep = np.ones(near.shape, bool)
        r, _, gain = transitions(near, oblique, keep)
        self.assertEqual((r['forward_gain'], r['forward_loss']), (4, 1))
        self.assertEqual([r['gain_right_'+k] for k in ('retained', 'lost', 'absent', 'added')], [1]*4)
        self.assertEqual(r['gap_change_pp'], -60.)
        self.assertEqual((r['omit_low_pp'], r['omit_high_pp']), (-100., -25.))
        self.assertFalse(gain[-1].any())
        keep[:4] = False
        r, _, _ = transitions(near, oblique, keep)
        self.assertEqual(r['empty_omissions'], 1)
        self.assertIsNone(r['omit_low_pp'])
        r, _, _ = transitions(near, oblique, np.zeros_like(keep))
        self.assertIsNone(r['gap_change_pp'])

    def test_mask_and_control_requirements(self):
        masks = np.full((3, 2, 2, 1, 3), 15, 'u1')
        delta = np.zeros((*masks.shape, 2))
        delta[1, :, 1] = [3., 4.]
        original = classify(delta, masks)
        masks[2, 0, 1, 0, 0] = 3  # Right shift uses different reports.
        masks[:, 0, 1, 0, 1] = 7  # Sites differ.
        masks[:, 0, :, 0, 2] = 7  # Same within this timing, different across timings.
        delta[0, 1, 0, 0, 0] = [0., 5.]  # Warning in one control.
        masks[:, 1, :, 0, 1] = 1
        delta[:, 1, :, 0, 1] = np.nan
        rows = summarize(original, classify(delta, masks))['view_direction.csv']
        self.assertEqual([r['eligible'] for r in rows], [6, 2, 1, 1])
        self.assertEqual(rows[1]['matched'], 3)
        self.assertEqual((rows[2]['gain_shared'], rows[3]['gain_unique']), (1, 0))
        with self.assertRaises(ValueError):
            classify(delta[:2], masks[:2])

    def test_published_margins_and_omissions(self):
        tables = calculate()
        check(ROOT, tables)
        with (ROOT/'view_geometry_contrast.csv').open() as f:
            prior = {(r['condition'], r['axis']): r for r in csv.DictReader(f) if r['shift_m'] == '25'}
        for r in tables['view_direction.csv']:
            age = r['condition']
            common = r['eligible']
            self.assertEqual((r['paths'], r['scheduled'], r['matched']), (10, 2880, 2843))
            for name, axis in [('forward', 'along'), ('right', 'right')]:
                base = prior[age, axis]
                self.assertEqual(r['quiet'], int(base['common']))
                for site in ('near', 'oblique'):
                    # Restriction can only remove outcomes within the excluded windows.
                    removed = int(base['common_'+site])-r[site+'_'+name]
                    self.assertTrue(0 <= removed <= r['quiet']-common)
            self.assertEqual(r['oblique_forward']-r['near_forward'], r['forward_gain']-r['forward_loss'])
            self.assertEqual(r['forward_gain'], sum(r['gain_right_'+k]
                             for k in ('retained', 'lost', 'absent', 'added')))
            gap = r['oblique_right']-r['oblique_forward']-r['near_right']+r['near_forward']
            self.assertEqual(round(100*gap/common, 6), r['gap_change_pp'])
            self.assertTrue(r['omit_low_pp'] <= r['gap_change_pp'] <= r['omit_high_pp'])
        a, b = tables['view_direction.csv'][-2:]
        self.assertEqual(a['gain_shared'], b['gain_shared'])
        self.assertTrue(max(0, a['forward_gain']+b['forward_gain']-a['eligible'])
                        <= a['gain_shared'] <= min(a['forward_gain'], b['forward_gain']))

    def test_direct_projection_counts(self):
        # Sum signed pixel offsets one receipt at a time without the window scorer.
        observations = {c: {} for c in TIMING}
        for i in range(len(PATHS)):
            path, lenses = geometry(i)
            draws = noise(SEED_OFFSET+i)
            for c in TIMING:
                positions, optical = trial(path, draws, c)
                comparisons = []
                for lens in lenses:
                    u, visible = lens.project(positions[[CASES.index(arm) for arm in TREATMENTS]])
                    self.assertTrue(visible.all())
                    comparisons.append((u-lens.project(optical)[0], lens.f))
                for h, kept in enumerate(draws.retained):
                    for j in (0, 4, 8):
                        packets = [t for t in range(j, j+4) if kept[t]]
                        if len(packets) < 2:
                            continue
                        labels = []
                        for differences, focal in comparisons:
                            warnings = []
                            for arm in differences:
                                sx = sum(arm[h, t, 0] for t in packets)
                                sy = sum(arm[h, t, 1] for t in packets)
                                warnings.append(1000*hypot(sx, sy) >= 5*focal*len(packets))
                            if warnings[0]:
                                break
                            labels.append(STATES[int(warnings[1])+2*int(warnings[2])])
                        if len(labels) == 2:
                            observations[c][i, h, j] = tuple(labels)
        common = observations['nominal'].keys() & observations['late100'].keys()
        tables = calculate()
        gains = []
        for r in tables['view_direction.csv']:
            values = observations[r['condition']]
            subset = common if r['scope'] == 'both_ages' else values.keys()
            counts = Counter(values[k] for k in subset)
            cells = [x for x in tables['view_direction_cells.csv']
                     if (x['scope'], x['condition']) == (r['scope'], r['condition'])]
            self.assertEqual(len(cells), 16)
            for x in cells:
                self.assertEqual(x['windows'], counts[x['near'], x['oblique']])
            self.assertEqual(len(subset), r['eligible'])
            score = {'neither': 0, 'right': 1, 'forward': -1, 'both': 0}
            diffs = {k: score[values[k][1]]-score[values[k][0]] for k in subset}
            omissions = []
            for path_id in range(len(PATHS)):
                rest = [v for k, v in diffs.items() if k[0] != path_id]
                omissions.append(round(100*sum(rest)/len(rest), 6))
            self.assertEqual((min(omissions), max(omissions)), (r['omit_low_pp'], r['omit_high_pp']))
            if r['scope'] == 'both_ages':
                gains.append({k for k in subset if values[k][0] in ('neither', 'right')
                              and values[k][1] in ('forward', 'both')})
        a, b = tables['view_direction.csv'][-2:]
        self.assertEqual((a['gain_shared'], a['gain_unique'], b['gain_unique']),
                         (len(gains[0] & gains[1]), len(gains[0]-gains[1]), len(gains[1]-gains[0])))
