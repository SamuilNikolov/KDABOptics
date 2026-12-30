"""Hand calculations for four-receipt horizontal bearing uncertainties."""
import unittest

import numpy as np

from .projection_display_uncertainty import Z, report_sd, replay, summarize


class Uncertainty(unittest.TestCase):
    def test_scheduled_lags(self):
        mask = np.array([3, 9, 15, 8], 'u1')
        rays = np.tile([0., 1.], (4, 4, 1))
        sd = report_sd(mask, rays, .5)
        self.assertAlmostEqual(sd[0]**2, 9*(2+2*.5)/4)
        self.assertAlmostEqual(sd[1]**2, 9*(2+2*.5**3)/4)
        self.assertAlmostEqual(sd[2]**2, 9*(4+2*(3*.5+2*.25+.125))/16)
        self.assertTrue(np.isnan(sd[3]))
        rays[0, 1] = [1., 0.]
        self.assertAlmostEqual(report_sd(mask, rays, .5)[0]**2, 9/2)
        rays[0, 1] = [0., 0.]
        with self.assertRaises(ValueError):
            report_sd(mask, rays)

    def test_noise_and_motion(self):
        mask = np.array([[15, 5, 1]], 'u1')
        b = np.tile([0., 1.], (1, 12, 1))
        reported = np.zeros_like(b)
        reported[:, :, 1] = 100+np.arange(12)*10
        noise = np.tile([3., 0.], (1, 12, 1))
        x = replay(mask, b, b, reported+noise, noise)
        np.testing.assert_allclose(x[0, :2, :, 0], 3.)
        self.assertTrue(np.isnan(x[0, 2]).all())
        self.assertAlmostEqual(x[0, 0, 2, 2], 1.5)

    def test_public_controls(self):
        import csv
        from pathlib import Path

        def read(name, *fields):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')
            with path.open(encoding='utf8') as f:
                rows = list(csv.DictReader(f))
            data = {tuple(r[k] for k in ('profile', 'clock', *fields)): r for r in rows}
            self.assertEqual(len(data), len(rows))
            return data

        data = read('display_uncertainty', 'sample', 'subset', 'stage', 'method')
        display = read('display', 'axis', 'shift_m', 'subset')
        self.assertEqual(len(data), 162)
        for key, r in data.items():
            profile, clock, sample, subset, stage, method = key
            if sample == 'full':
                original = display[profile, clock, 'control', '0', subset]
                self.assertEqual(r['paired'], original['estimates'])
                self.assertEqual(int(r['usable']), int(original['scheduled'])-int(original['unavailable']))
                if stage == 'measured':
                    self.assertEqual(r['large'], original['at_least_25'])
            else:
                self.assertEqual((profile, clock, sample), ('guarded', 'shared', 'without_recording'))
                self.assertEqual(int(r['scheduled']), 54*96*3)
            base = data[key[:4]+('measured', method)]
            corr = data[key[:5]+('correlated',)]
            self.assertEqual(int(r['outside'])-int(base['outside']), int(r['entered_outside'])-int(r['left_outside']))
            self.assertEqual(int(r['outside'])-int(corr['outside']),
                             int(r['gained_vs_correlated'])-int(r['lost_vs_correlated']))
            self.assertAlmostEqual(100*int(r['outside'])/int(r['paired']), float(r['pooled_pct']), places=6)
            self.assertLessEqual(float(r['omit_min_pct']), float(r['equal_pct']))
            self.assertLessEqual(float(r['equal_pct']), float(r['omit_max_pct']))
            if subset == 'all':
                for col in ('paired', 'large', 'outside', 'entered_outside', 'left_outside',
                            'gained_vs_correlated', 'lost_vs_correlated'):
                    self.assertEqual(int(r[col]), sum(int(data[key[:3]+(s, stage, method)][col])
                                                       for s in ('quiet', 'warned')))
        key = ('guarded', 'shared', 'full')
        self.assertEqual([int(data[key+(s, 'epoch', 'correlated')]['outside']) for s in ('all', 'warned', 'quiet')],
                         [511, 82, 429])

    def test_matched_original_selection(self):
        code = np.array([[[1, 2, 0]], [[2, 2, 1]]])
        x = np.ones((*code.shape, 3, 3))
        x[..., 0] = 0.
        x[0, 0, 1, 0, 0] = 25.
        x[1, 0, 0, 1, 0] = 2.
        x[1, 0, 1, 1, 0] = Z
        x[code == 0] = np.nan
        rows = list(summarize('guarded', 'shared', np.array([1, 2]), code, x, np.ones(2, bool), 'all'))
        r, = [v for v in rows if v['subset']=='warned' and v['stage']=='exposure' and v['method']=='correlated']
        self.assertEqual((r['paired'], r['outside'], r['left_outside'], r['entered_outside']), (3, 1, 1, 1))
        self.assertEqual((r['equal_pct'], r['omit_min_pct'], r['omit_max_pct']), (25., 0., 50.))
