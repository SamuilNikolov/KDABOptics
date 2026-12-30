import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .projection_support_figure import LEVELS, SOURCE, series


class SupportFigure(unittest.TestCase):
    def test_paired_denominator(self):
        data = series(SOURCE)
        self.assertAlmostEqual(data['along'][LEVELS.index(25)][0], 100.*920/11102)
        self.assertAlmostEqual(data['right'][-1][-1], 100.*3208/11102)
        self.assertAlmostEqual(data['right'][0][2], 100.*1181/11102)
        for group in data.values():
            for bar in group:
                self.assertAlmostEqual(sum(bar), 100.)

    def test_incomplete_or_corrupt(self):
        with SOURCE.open(newline='') as f:
            rows = [r for r in csv.DictReader(f) if (r['profile'], r['clock']) == ('guarded', 'shared')]
        first = next(r for r in rows if r['shift_m'] == '100')
        rest = [r for r in rows if r is not first]
        with TemporaryDirectory() as folder:
            target = Path(folder)/'partial.csv'
            for altered in [rest, rows+[first], rest+[dict(first, new_warnings='20000')]]:
                with target.open('w', newline='') as f:
                    writer = csv.DictWriter(f, fieldnames=first)
                    writer.writeheader()
                    writer.writerows(altered)
                with self.assertRaises(ValueError):
                    series(target)
