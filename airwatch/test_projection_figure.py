import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .projection_figure import SOURCE, series
from . import view_geometry_figure


class ProjectionFigure(unittest.TestCase):
    def test_published_figure(self):
        levels, data = series(SOURCE)
        self.assertEqual(len(levels), 17)
        j = levels.index(25)
        self.assertAlmostEqual(data['along', 'fixed'][j], 100.*1625/11102)
        self.assertAlmostEqual(data['right', 'train99'][j], 100.*2954/11102)
        self.assertAlmostEqual(data['right', 'coverage'][-1], 100.*7894/15840)

    def test_bad_inputs(self):
        with SOURCE.open(newline='') as f:
            rows = list(csv.reader(f))
        rows = [rows[0]]+[r for r in rows[1:] if r[:2] == ['guarded', 'shared']]
        with TemporaryDirectory() as folder:
            target = Path(folder)/'partial.csv'
            for altered in [rows[:-1], rows+[rows[-1]]]:
                with target.open('w', newline='') as f:
                    csv.writer(f).writerows(altered)
                with self.assertRaises(ValueError):
                    series(target)

    def test_exact_view_rates_per_scheduled_window(self):
        data = view_geometry_figure.series()
        self.assertEqual(len(data), 30)
        for view, control, forward in (('near', 82, 163), ('oblique', 88, 2214)):
            self.assertAlmostEqual(data['nominal', view, 0], 100.*control/2880)
            self.assertAlmostEqual(data['nominal', view, 25], 100.*forward/2880)
        self.assertAlmostEqual(data['receipt', 'oblique', 0], 100.*2762/2880)
        self.assertAlmostEqual(data['late100', 'oblique', 25], 100.*1622/2880)
        self.assertEqual(data['geometry', 'near', 0], 0.)
        self.assertEqual(data['geometry', 'oblique', 0], 0.)
