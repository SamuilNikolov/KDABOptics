import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_retiming import ARMS, OFFSETS, ZERO, events, integer_matches, summarize


class RetimingTests(unittest.TestCase):
    def setUp(self):
        self.age = np.full((1, 12), .5)
        self.kept = np.ones_like(self.age, bool)

    def test_exact_ties_gaps_and_loss(self):
        slots = np.array([74, 75, 76, 104])
        idx = integer_matches(slots, self.age, self.kept)
        self.assertEqual(idx[:, 0, 0].tolist(), [0]*3+[1]*8+[2]*2)
        self.assertEqual(idx[:, 0, 1].tolist(), [3]*11+[-1]*2)
        self.assertTrue((idx[:, 0, 2:] == -1).all())
        self.kept[0, 0] = False
        self.assertTrue((integer_matches(slots, self.age, self.kept)[:, 0, 0] == -1).all())

    def test_reject_other_lattices(self):
        self.age[0, 1] = .50001
        with self.assertRaises(ValueError):
            integer_matches(np.array([75]), self.age, self.kept)

    def test_exact_boundary_only(self):
        # A 100 ms gap admits two observations at its midpoint, with earlier priority.
        idx = integer_matches(np.array([74, 77]), self.age, self.kept)
        self.assertEqual(idx[ZERO+4, 0, 0], 0)
        self.assertEqual(idx[ZERO+5, 0, 0], 1)

    def test_classification_priority(self):
        mask = np.full((len(OFFSETS), len(ARMS), 2, 6), 15, 'u1')
        score = np.zeros((*mask.shape, 2))
        score[:, 1, :, :5, 0] = 5.
        mask[0, :, :, 0] = 1
        score[0, :, :, 0] = np.nan
        score[1, 0, :, :2, 0] = 6.
        score[2, 1, :, 0:3, 0] = 0.
        mask[-1, :, :, 3] = 7
        score[-1, 1, :, 5, 0] = 7.
        records = [(score[:, :, i], mask[:, :, i]) for i in range(2)]
        control, shifted, *_ = summarize('test', 'test', [1, 2], records)
        self.assertEqual(control['only_nonzero'], 4)
        self.assertEqual(shifted['at_zero'], 10)
        self.assertEqual(shifted['lost_support'], 2)
        self.assertEqual(shifted['new_control'], 2)
        self.assertEqual(shifted['quiet'], 2)
        self.assertEqual(shifted['all_offsets'], 4)
        self.assertEqual(shifted['stable_same_membership'], 2)
        self.assertEqual(shifted['only_nonzero'], 2)
        self.assertAlmostEqual(shifted['equal_pct'], 100/3, places=5)
        score[0, 0, 0, 0] = 0.
        with self.assertRaises(ValueError):
            events(score, mask)

    def test_equal_passages(self):
        mask = np.full((13, len(ARMS), 1), 3, 'u1')
        quiet = np.zeros((*mask.shape, 2))
        loud = quiet.copy()
        loud[:, 0, 0, 0] = 6.
        loud[0, 0, 0, 0] = 4.
        loud[:, 1, 0, 0] = 6.
        records = [(loud, mask), (quiet, mask), (quiet, mask)]
        a, b, *_ = summarize('test', 'test', [1, 2, 2], records)
        self.assertEqual(a['quiet'], 1)
        self.assertEqual(b['all_offsets'], 0)
        loud[0, 0, 0, 0] = 6.
        a = next(summarize('test', 'test', [1, 2, 2], records))
        self.assertEqual(a['equal_pct'], 50.)
        self.assertAlmostEqual(a['pooled_pct'], 100/3, places=5)
        self.assertEqual((a['omit_low_pct'], a['omit_high_pct']), (0., 100.))

    def test_public_table(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'
        def table(name):
            with (root/name).open(encoding='utf8', newline='') as source:
                data = list(csv.DictReader(source))
            keyed = {(r['profile'], r['clock'], r['axis'], int(r['shift_m'])): r for r in data}
            self.assertEqual(len(keyed), len(data))
            return keyed
        original = table('report_projection.csv')
        rows = table('projection_retiming.csv')
        self.assertEqual(set(rows), {(p, c, axis, m) for p in ('guarded', 'bundled')
                                     for c in ('shared', 'late100') for axis, m in ARMS})
        for key, row in rows.items():
            ref = original[key]
            self.assertEqual(row['scheduled'], ref['windows'])
            self.assertEqual(row['at_zero'], ref['gained_alerts' if key[-1] else 'warnings'])
            self.assertEqual(row['supported_zero'], ref['matched'])
            self.assertEqual(row['events_+0'], row['at_zero'])
            counts = [int(row[f'events_{k:+d}']) for k in OFFSETS]
            n = int(row['all_offsets'])
            self.assertLessEqual(n, min(counts))
            self.assertGreaterEqual(int(row['any_offset']), max(counts))
            self.assertEqual(int(row['at_zero']), n+sum(int(row[x]) for x in
                             ('quiet', 'new_control', 'lost_support')))
            self.assertEqual(int(row['any_offset']), int(row['at_zero'])+int(row['only_nonzero']))
            self.assertLessEqual(int(row['stable_same_membership']), n)
            self.assertLessEqual(n, int(row['supported_all']))
            self.assertLessEqual(int(row['supported_all']), int(row['supported_zero']))
            self.assertAlmostEqual(float(row['pooled_pct']), 100*n/int(row['scheduled']), places=5)
            self.assertLessEqual(float(row['omit_low_pct']), float(row['equal_pct']))
            self.assertLessEqual(float(row['equal_pct']), float(row['omit_high_pct']))
