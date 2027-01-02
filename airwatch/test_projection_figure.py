import csv
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .projection_figure import SOURCE, series
from . import view_geometry_figure


class ProjectionFigure(unittest.TestCase):
    def test_sign_denominators_and_order(self):
        from .projection_vector_schedule import GROUPS, TABLE, read
        from .projection_sign_figure import label, series as contrasts
        rows, groups = read(TABLE), read(GROUPS)
        data = contrasts(rows, groups)
        self.assertEqual(data, contrasts(rows[::-1], groups[::-1]))
        expected = []
        for g in groups:
            n = int(g['scheduled'])
            a, b = int(g['forward_correct']), int(g['right_correct'])
            f, r = int(g['forward_warn']), int(g['right_warn'])
            expected.append((str(n), f'{a}/{f}', f'{b}/{r}', Fraction(100*(b-a), n),
                             100*(Fraction(b, r)-Fraction(a, f))))
        self.assertEqual(data[:-2], sorted(expected, key=lambda x: x[3]))
        self.assertEqual(data[-2], ('Pooled', '691/1,098', '2,401/3,839', Fraction(171000, 5280),
                                    Fraction(240100, 3839)-Fraction(69100, 1098)))
        self.assertEqual(data[-1], ('Equal passage weights', '', '',
                                   *(sum(r[i] for r in expected)/9 for i in (3, 4))))
        self.assertEqual([[label(v) for v in row[3:]] for row in data[-3:]],
                         [['+72.50', '−26.46'], ['+32.39', '−0.39'], ['+26.12', '−0.57']])
        self.assertEqual(label(Fraction(145, 8)), '+18.12')
        self.assertEqual(label(data[0][3]), '0.00')
        with self.assertRaises(ValueError):
            contrasts(rows, groups[:-1])

    def test_passage_claims(self):
        from .projection_vector_schedule import GROUPS, TABLE, read
        from .projection_sign_figure import label, series as contrasts
        data = contrasts(read(TABLE), read(GROUPS))
        p = Path(__file__).resolve().parents[1]/'paper'
        body = (p/'sections/results.tex').read_text(encoding='utf8')
        discussion = (p/'sections/discussion.tex').read_text(encoding='utf8')
        conclusion = (p/'sections/conclusion.tex').read_text(encoding='utf8')
        outline = (p/'outline.tex').read_text(encoding='utf8')
        self.assertIn('rightward minus forward differences in percentage points', body)
        self.assertIn(r'\includegraphics[width=\textwidth]{figures/sign.pdf}', body)
        self.assertEqual(sum(r[3] > 0 for r in data[:-2]), 8)
        self.assertEqual(sum(r[3] == 0 for r in data[:-2]), 1)
        self.assertEqual(sum(r[4] < 0 for r in data[:-2]), 6)
        self.assertEqual(sum(r[4] > 0 for r in data[:-2]), 3)
        self.assertIn('more correct signs per scheduled replay on eight passages and tied on one', body)
        self.assertIn('higher on three passages and lower on six', body)
        self.assertIn(f"The pooled difference of {label(data[-2][3])[1:]} percentage points fell to "
                      f"{label(data[-1][3])[1:]} with equal passage weights", body)
        self.assertIn('1/99', [r[1] for r in data[:-2]])
        self.assertIn('one of 99 warnings on one passage and ten of ten on another', body)
        self.assertEqual(data[-3][:3], ('960', '10/10', '706/960'))
        self.assertIn('all ten forward warnings gave the correct sign. The other 950 replays gave no '
                      'forward warning', discussion)
        self.assertIn('all 960 replays and the fit gave 706 correct signs', discussion)
        self.assertIn('In eight of the nine passages the rightward shift more often yielded both', conclusion)
        self.assertIn('on eight passages and tied on one. Among warnings its fraction correct was lower on six',
                      outline)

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
