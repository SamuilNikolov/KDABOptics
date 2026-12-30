import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .projection_onset_figure import SOURCE, series


class OnsetFigure(unittest.TestCase):
    def test_published_results(self):
        data = series(SOURCE)
        self.assertAlmostEqual(data['step', 'right'][0][-1], 100.*3439/5280)
        self.assertAlmostEqual(data['ramp', 'along'][0][4], 100.*56/5280)
        self.assertAlmostEqual(data['ramp', 'right'][1][-1], 53.854167)

    def test_invalid_results(self):
        with SOURCE.open(newline='') as f:
            rows = list(csv.DictReader(f))
        chosen = [r for r in rows if (r['profile'], r['clock'], r['rule'], r['shift_m'])
                  == ('guarded', 'shared', 'fixed', '25')]
        with TemporaryDirectory() as folder:
            target = Path(folder)/'partial.csv'
            for altered in [chosen[:-1], chosen+chosen[:1],
                            [dict(chosen[0], incremental_1s='5280')]+chosen[1:],
                            [dict(chosen[0], balanced_1s='nan')]+chosen[1:]]:
                with target.open('w', newline='') as f:
                    writer = csv.DictWriter(f, fieldnames=chosen[0])
                    writer.writeheader()
                    writer.writerows(altered)
                with self.assertRaises(ValueError):
                    series(target)
