from types import SimpleNamespace
import unittest

from .check_archive import METRICS,read
from .first_bounds import PARAMS,First,bounds


def example():
    def row(**kw):
        return dict(uncalibrated_scale_m=2.,minimum_timing_only_m=10.,
                    width_timing_only_m=20.,**kw)
    return dict(status='measured',timing_allowance_s=.25,samples=18,
        linked=row(optical_right_up_m=[20.,0.],velocity_mps=[40.,0.]),
        enu=row(report_enu_m=[0.,0.,-20.],velocity_mps=[0.,0.,-40.]))


class BoundsTests(unittest.TestCase):
    def test_frozen_values_match_calibration(self):
        data = read(METRICS/'allowance_899'/'manifest.json')['params']
        for m,rules in PARAMS.items():
            for name,v in rules.items():
                self.assertEqual(v,(data[m][name]['b'],data[m][name]['k']))

    def test_components_and_nonnegative_magnitudes(self):
        f = example()
        r = bounds(f)
        a = r['optical_disagreement']['floor']
        self.assertAlmostEqual(a['magnitude_m'][0],1.)
        self.assertAlmostEqual(a['components_m']['right'][1],39.)
        self.assertEqual(r['reported_step']['floor']['magnitude_m'][0],0.)
        self.assertAlmostEqual(r['reported_step']['floor']['components_m']['up'][0],-40.)
        f['timing_allowance_s'] = .5
        with self.assertRaises(ValueError):
            bounds(f)

    def test_never_replace_first_with_available_fit(self):
        s = First()
        h = SimpleNamespace(rows=[0]*12)
        first = s.push(h,dict(status='insufficient_history',samples=12))
        self.assertNotIn('optical_disagreement',first)
        h.rows = [0]*18
        self.assertIsNone(s.push(h,example()))
        h.rows = [0]
        self.assertIsNone(s.push(h,None))
        h.rows = [0]*18
        self.assertEqual(s.push(h,example())['status'],'measured')
        self.assertIsNone(s.push(h,example()))
