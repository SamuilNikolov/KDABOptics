"""Paired sensitivity on complete encounters, with an explicit indeterminate category."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_peak_interval import FIELDS, decisions, reduce_band


def rows(study):
    with (Path(__file__).resolve().parents[1]/f'docs/metrics/projection_{study}.csv').open() as source:
        return list(csv.DictReader(source))


class PeakIntervalTest(unittest.TestCase):
    def setUp(self):
        self.mask = np.full((3, 2, 2, 3), 15, 'u1')
        self.score = np.zeros(self.mask.shape)
        self.edges = np.array([5., 6., 7.])

    def count(self):
        code = decisions(self.score, self.mask, self.edges)
        flags = reduce_band(code, self.mask, 1)
        return dict(zip(FIELDS, np.moveaxis(flags, -1, 0), strict=True))

    def test_strict_boundaries_and_moving_warning(self):
        for i in range(3):
            self.score[i, 1, 0, i] = 5.
            self.score[i, 1, 1, i] = 6.
        result = self.count()
        self.assertTrue(result['eligible_all'].all())
        np.testing.assert_array_equal(result['persistent'][:, 1], [[1, 1], [0, 1], [0, 0], [0, 0]])
        self.assertFalse(result['variable'].any())
        self.assertEqual(result['never'].sum(), 13)

    def test_control_change(self):
        self.score[0, 0, 0, 0] = 10
        self.score[:, 1, 0, 1] = 10
        self.score[2, 1, 1, 2] = 10
        r = self.count()
        self.assertTrue(r['variable'][:, 0, 0].all())
        self.assertTrue(r['nominal'][:, 1, 0].all())
        self.assertTrue(r['variable'][:, 1, 1].all())
        for field in ('eligible_all', 'persistent', 'variable', 'never', 'nominal_on_eligible'):
            self.assertFalse(r[field][:, 1, 0].any())

    def test_missing_and_different_reports(self):
        self.mask[0, 1, 0, 1] = 3
        self.mask[2, 0, 1, 0] = 8
        self.score[2, 0, 1, 0] = np.nan
        r = self.count()
        self.assertTrue(r['nominal_support'].all())
        self.assertTrue(r['never'][:, 0, 0].all())
        self.assertFalse(r['supported_all'][:, 1].any())
        self.assertFalse(r['never'][:, :, 1].any())

    def test_invalid(self):
        with self.assertRaises(ValueError):
            decisions(self.score, self.mask, np.array([5., np.nan, 7.]))
        self.mask[0, 1, 0, 1] = 1
        with self.assertRaises(ValueError):
            self.count()

    def test_reconcile_tables(self):
        prior = {(x['clock'], x['axis'], x['shift_m'], x['start_ms']): x for x in rows('interval')
                 if x['profile'] == 'guarded' and x['unit'] == 'encounter'}
        limits = {(x['clock'], x['rule'], x['axis'], x['measure']): int(float(x['original']))
                  for x in rows('peak') if x['measure'] in ('complete_count', 'complete_warnings',
                                                             'eligible', 'event')}
        current = rows('peak_interval')
        self.assertEqual(len(current), 80)
        seen = set()
        for row in current:
            clock, rule, axis, shift, start = [row[k] for k in ('clock', 'rule', 'axis', 'shift_m', 'start_ms')]
            seen.add((clock, rule, axis, shift, start))
            ref = prior[clock, axis, shift, start]
            if rule == 'fixed':
                for name in FIELDS[:6]:
                    self.assertEqual(row[name], ref[name])
            elif int(shift) >= 0:
                count, events = ('complete_count', 'complete_warnings') if not int(shift) else ('eligible', 'event')
                self.assertEqual(int(row['nominal_eligible']), limits[clock, rule, axis, count])
                self.assertEqual(int(row['nominal']), limits[clock, rule, axis, events])
            den = int(row['eligible_all'])
            lo, var, never = [int(row[k]) for k in ('persistent', 'variable', 'never')]
            self.assertEqual(den, lo+var+never)
            self.assertAlmostEqual(float(row['low_pct']), 100*lo/den, places=5)
            self.assertAlmostEqual(float(row['high_pct']), 100*(lo+var)/den, places=5)
            self.assertEqual(int(row['common_persistent'])+int(row['removed_vs_fixed']),
                             int(ref['persistent'])+int(row['added_vs_fixed']))
            if not int(shift):
                self.assertEqual(int(row['low_ok']), int(lo*20 <= den))
                self.assertEqual(int(row['high_ok']), int((lo+var)*20 <= den))
            else:
                self.assertEqual(row['low_ok']+row['high_ok'], '')
        self.assertEqual(len(seen), 80)
