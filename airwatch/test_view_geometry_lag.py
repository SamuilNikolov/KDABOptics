"""Arithmetic checks for the plotted series and paired 100 ms sensitivity."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .view_geometry import check
from .view_geometry_figure import SOURCE, series
from .view_geometry_lag import calculate, transitions


class TimingChanges(unittest.TestCase):
    def test_loss_gain_and_restriction(self):
        base = np.array([[[1, 0, 0]], [[0, 1, 1]], [[0, 1, 0]]], bool)
        late = np.array([[[1, 1, 0]], [[0, 0, 1]], [[0, 0, 1]]], bool)
        common = np.array([[[1, 0, 0]], [[0, 1, 1]], [[0, 1, 0]]], bool)
        row = transitions(base, late, common)
        self.assertEqual([row[k] for k in ('more', 'same', 'fewer')], [1, 1, 1])
        self.assertEqual((row['gained'], row['lost'], row['difference_pp']), (2, 2, 0.))
        self.assertEqual((row['common_nominal'], row['common_delayed']), (4, 2))
        with self.assertRaises(ValueError):
            transitions(base, late[:1], common)

    def test_groups_cover_flights_and_match_plot(self):
        tables = calculate()
        check(SOURCE.parent, tables)
        plotted = series()
        rows = tables['view_geometry_lag.csv']
        self.assertEqual(len(rows), 12)
        for start in range(0, len(rows), 3):
            total, low, high = rows[start:start+3]
            for k, v in total.items():
                if k not in ('view', 'shift_m', 'speed_mps', 'difference_pp'):
                    self.assertEqual(v, low[k]+high[k])
            self.assertEqual(total['delayed']-total['nominal'], total['gained']-total['lost'])
            for col, clock in [('nominal', 'nominal'), ('delayed', 'late100')]:
                for suffix, m in [('', total['shift_m']), ('_control', 0)]:
                    self.assertAlmostEqual(total[col+suffix]*100./total['scheduled'],
                                           plotted[clock, total['view'], m])

    def test_reject_partial_plot(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/'partial.csv'
            source.write_bytes(b'\n'.join(SOURCE.read_bytes().splitlines()[:-1]))
            with self.assertRaises(ValueError):
                series(source)


if __name__ == '__main__':
    unittest.main()
