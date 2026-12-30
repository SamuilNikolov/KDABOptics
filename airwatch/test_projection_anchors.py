"""Hand-scored substitutions and consistency with public baseline decisions."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_anchors import ARMS, SHAPE, differences, images, paired_events, replace

TABLES = Path(__file__).resolve().parents[1]/'docs'/'metrics'


class AnchorComparison(unittest.TestCase):
    def test_exact_packet_membership_and_missing(self):
        offset = np.full((*SHAPE, 2), np.nan)
        offset[0, :4] = [[2., -2.], [1., 1.], [6., 4.], [0., 0.]]
        tags = np.zeros(SHAPE, 'u1')
        tags[0, :4] = [1, 2, 1, 1]
        delta = np.full((96, 3, 2), np.nan)
        delta[0, 0] = [-1., 2.]
        masks = np.zeros((96, 3), 'u1')
        masks[0, 0] = 5
        result, marked = replace(delta, masks, offset, tags, 2000.)
        np.testing.assert_equal(result[0, 0], [1., 2.5])
        self.assertFalse(marked.any())
        self.assertTrue(np.isnan(result[0, 1:]).all())
        masks[0, 0] = 7
        self.assertEqual(replace(delta, masks, offset, tags, 2000.)[1].sum(), 1)
        masks[0, 1] = 3
        with self.assertRaises(ValueError):
            replace(delta, masks, offset, tags, 2000.)

    def test_no_borrowing_after_a_failed_lock(self):
        slots = np.full(SHAPE, -1)
        code = np.full(SHAPE, 5)
        trajectory = np.zeros((131, 3))
        measured, target, audit = images(None, slots, code, {}, trajectory)
        self.assertTrue(np.isnan(measured).all() and np.isnan(target).all() and not audit.any())
        slots[0, 0], code[0, 0] = 479, 0
        with self.assertRaises(ValueError):
            images(None, slots, code, {}, trajectory)

    def test_quiet_baseline_and_different_mask(self):
        masks = np.full((len(ARMS), 1, 1, 3), 15, 'u1')
        masks[1, 0, 0, 2] = 7
        observed = np.zeros((*masks.shape, 2))
        ref = observed.copy()
        observed[1] = [3., 4.]
        ref[1] = [0., -5.]
        ref[0, 0, 0, 0] = [0., -5.]
        scores = paired_events(observed, ref, masks, masks == 0)
        self.assertEqual(scores['measured_new'][1].sum(), 2)
        self.assertEqual(scores['reference_new'][1].sum(), 1)
        self.assertEqual(scores['new_both'][1].sum(), 1)
        self.assertEqual(scores['reference_only'][0].sum(), 1)

    def test_passage_weights(self):
        a = np.zeros((3, 2), bool)
        b = a.copy()
        b[:2] = True
        vals = differences(a, b, np.array([4, 4, 5]))
        self.assertEqual(vals['pooled_pp'], 66.666667)
        self.assertEqual(vals['equal_pp'], 50.)
        self.assertEqual((vals['omit_low_pp'], vals['omit_high_pp']), (0., 100.))

    def test_every_baseline_count_and_group(self):
        keys = ('profile', 'clock', 'axis', 'shift_m')
        with (TABLES/'report_projection.csv').open() as f:
            parent = {tuple(r[k] for k in keys): r for r in csv.DictReader(f) if abs(int(r['shift_m'])) in (0, 25)}
        with (TABLES/'projection_anchors.csv').open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual((len(parent), len(rows)), (40, 120))
        cells = {(*[r[k] for k in keys], r['subset']): r for r in rows}
        for key, original in parent.items():
            total, near, far = [cells[*key, sub] for sub in ('all', 'near', 'flagged')]
            for column, base in [('usable', 'usable'), ('windows', 'windows'), ('measured', 'warnings'),
                                 ('matched', 'matched'), ('measured_new', 'gained_alerts')]:
                self.assertEqual(total[column], original[base])
            for k in list(total)[7:21]:
                self.assertEqual(int(total[k]), int(near[k])+int(far[k]))
            for part in (total, near, far):
                for anchor in ('measured', 'reference'):
                    self.assertEqual(int(part[anchor]), int(part[anchor+'_only'])+int(part['both']))
                    self.assertEqual(int(part[anchor+'_new']), int(part['new_'+anchor+'_only'])+int(part['new_both']))


if __name__ == '__main__':
    unittest.main()
