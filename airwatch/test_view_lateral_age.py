"""Verify lateral timing comparisons from original marginals and independent ray sums."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .view_geometry import PATHS, RECEIPTS, SEED_OFFSET, VIEWS, check, geometry, noise
from .view_lateral_age import calculate, classify, difference, summarize


ROOT = Path(__file__).resolve().parents[1]/'docs/metrics'


def direct(index):
    """Reconstruct the projected residuals from positions and the two lens bases."""
    path, lenses = geometry(index)
    draws = noise(SEED_OFFSET+index)
    keep = draws.retained.reshape(-1, 3, 4)
    counts = keep.sum(axis=2)
    valid = counts >= 2
    states = []
    for age in (.5, .6):
        frame = (RECEIPTS-age-draws.jitter)*30
        k = frame.astype(int)
        p = path[k]+(frame-k)[..., None]*(path[k+1]-path[k])
        step = path[k+1, :2]-path[k, :2]
        heading = np.arctan2(step[..., 0], step[..., 1])
        right = np.stack((np.cos(heading), -np.sin(heading), np.zeros_like(heading)), axis=-1)
        cases = np.stack([p+draws.noise[..., :3]+d*right for d in (0, -25, 25)])
        states.append((p, right, cases))
    optical = path[75:435:30]
    decision = {}
    for site, lens in zip(VIEWS, lenses):
        # Compare the signed projections of age displacement and a rightward metre
        # without reversing the ray. Reversing both signs leaves their product intact.
        rays = optical-lens.eye
        def perpendicular(x):
            return x[..., 0]*rays[:, 1]-x[..., 1]*rays[:, 0]
        delay = perpendicular(states[1][0]-states[0][0])
        sign = np.sign(delay*perpendicular(states[1][1]))
        if not (np.all(sign == 1) or np.all(sign == -1)):
            raise AssertionError('no constant projected sign')
        opposed = 'right' if sign[0, 0] < 0 else 'left'
        outcomes = []
        def image(ray):
            return (ray@np.column_stack((lens.right, lens.down)))/(ray@lens.forward)[..., None]
        for _, _, cases in states:
            residual = image(cases-lens.eye)-image(rays)
            block = residual.reshape(3, -1, 3, 4, 2)
            mean = np.where(keep[..., None], block, 0.).sum(axis=-2)/np.maximum(counts[..., None], 1)
            warned = (mean**2).sum(axis=-1) >= .005**2
            valid &= ~warned[0]
            outcomes.append({'left': warned[1], 'right': warned[2]})
        for d in ('left', 'right'):
            flags = tuple(x[d] for x in outcomes)
            decision[site, d] = flags
            decision[site, 'opposed' if d == opposed else 'reinforced'] = flags
    return valid, decision


class LateralAge(unittest.TestCase):
    def test_paired_eligibility(self):
        masks = np.full((3, 2, 2, 1, 3), 15, 'u1')
        delta = np.zeros((*masks.shape, 2))
        delta[2, :, 1] = [3., 4.]
        angles = np.array([[[1, -1], [1, -1]], [[-1, 1], [-1, 1]]])
        first = classify(delta, masks)
        masks[2, 0, 1, 0, 0] = 7  # Changed displacement membership.
        masks[:, 0, 1, 0, 1] = 7  # Changed site membership.
        masks[:, 1, :, 0, 1] = 3  # Changed age membership.
        delta[0, 1, 0, 0, 2] = [0., 5.]  # One unshifted warning.
        delta[2] = 0.
        rows = summarize(first, classify(delta, masks), angles)['view_lateral_age.csv']
        data = {(x['group'], x['site'], x['displacement']): x for x in rows}
        r = data['all', 'oblique', 'opposed']
        self.assertEqual((r['scheduled'], r['matched'], r['eligible']), (6, 3, 2))
        self.assertEqual((r['lost'], r['absent']), (1, 1))
        self.assertEqual(data['approach', 'oblique', 'opposed']['lost'], 1)
        self.assertEqual(data['recession', 'oblique', 'reinforced']['lost'], 1)
        angles[1, 1, 1] = -1
        with self.assertRaises(ValueError):
            summarize(first, first, angles)

    def test_unequal_and_empty_support(self):
        valid = np.array([[[1, 0, 0]], [[1, 1, 1]]], bool)
        a = np.zeros_like(valid)
        b = a.copy()
        b[0] = True
        def result(keep):
            return difference((b, a), (a, b), keep)
        r = result(valid)
        self.assertEqual((r['pooled_pp'], r['equal_path_pp']), (-50., -100.))
        self.assertEqual((r['omit_low_pp'], r['omit_high_pp']), (-200., 0.))
        valid[1] = False
        self.assertEqual(result(valid)['empty_omissions'], 1)
        self.assertIsNone(result(valid)['omit_low_pp'])
        valid[:] = False
        self.assertIsNone(result(valid)['pooled_pp'])
        self.assertIsNone(result(valid)['equal_path_pp'])

    def test_prior_tables(self):
        tables = calculate()
        check(ROOT, tables)
        with (ROOT/'view_geometry_contrast.csv').open() as f:
            older = {(r['condition'], int(r['shift_m'])): r
                     for r in csv.DictReader(f) if r['axis'] == 'right'}
        with (ROOT/'view_direction.csv').open() as f:
            both = {r['condition']: r for r in csv.DictReader(f) if r['scope'] == 'both_ages'}
        rows = tables['view_lateral_age.csv']
        self.assertEqual(len(rows), 24)
        for site in VIEWS:
            all_rows = {r['displacement']: r for r in rows if r['group'] == 'all' and r['site'] == site}
            for name, shift in [('left', -25), ('right', 25)]:
                row = all_rows[name]
                for label, age in [('nominal', 'nominal'), ('older', 'late100')]:
                    previous = older[age, shift]
                    self.assertEqual(row[label+'_own'], int(previous['common_'+site]))
                    self.assertEqual(row['quiet_'+label], int(previous['common']))
                    self.assertEqual(row['eligible'], int(both[age]['eligible']))
                    if name == 'right':
                        self.assertEqual(row[label], int(both[age][site+'_right']))
            for key in ('nominal', 'older', 'persistent', 'absent', 'gained', 'lost'):
                self.assertEqual(all_rows['left'][key]+all_rows['right'][key],
                                 all_rows['opposed'][key]+all_rows['reinforced'][key])

    def test_independent_reconstruction(self):
        paths = [direct(i) for i in range(len(PATHS))]
        tables = calculate()
        groups = {'all': paths, 'approach': paths[:5], 'recession': paths[5:]}
        for row in tables['view_lateral_age.csv']:
            values = []
            for valid, outcomes in groups[row['group']]:
                a, b = outcomes[row['site'], row['displacement']]
                values.extend((a[valid]*2+b[valid]).tolist())
            self.assertEqual(len(values), row['eligible'])
            for i, key in enumerate(('absent', 'gained', 'lost', 'persistent')):
                self.assertEqual(values.count(i), row[key])
        for row in tables['view_lateral_age_difference.csv']:
            rates = []
            totals = []
            for valid, outcomes in groups[row['group']]:
                def change(d):
                    a, b = outcomes[row['site'], d]
                    return int(b[valid].sum())-int(a[valid].sum())
                effect = change('opposed')-change('reinforced')
                rates.append(100*effect/int(valid.sum()))
                totals.append(effect)
            omitted = [(sum(rates)-x)/(len(rates)-1) for x in rates]
            self.assertEqual((row['lower'], row['tied'], row['higher']),
                             (sum(x < 0 for x in rates), rates.count(0), sum(x > 0 for x in rates)))
            for field, expected in [('pooled_pp', 100*sum(totals)/row['eligible']),
                                    ('equal_path_pp', sum(rates)/len(rates)),
                                    ('omit_low_pp', min(omitted)), ('omit_high_pp', max(omitted))]:
                self.assertAlmostEqual(row[field], expected, places=6)


if __name__ == '__main__':
    unittest.main()
