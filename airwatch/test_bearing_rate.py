import unittest

import numpy as np

from .bearing_rate import RayHistory,fit,compare,WINDOWS
from .geometry import unit


def observations(velocity=(25.,0.,3.)):
    return [(i/30.,dict(track=8,eye_enu=[0.,0.,0.],
                        ray_enu=unit(np.array([0.,2000.,0.])+np.array(velocity)*i/30.)))
            for i in range(-30,31)]


class BearingRateTests(unittest.TestCase):
    def test_signed_components_and_radial_ambiguity(self):
        for window in WINDOWS:
            rate = fit(observations(),0.,window)
            np.testing.assert_allclose(rate['rate_rad_s'],[.0125,.0015],atol=2.e-6)
            a = compare(rate,[0.,2000.,0.],[35.,250.,1.],2000.)
            b = compare(rate,[0.,2000.,0.],[35.,0.,1.],2000.)
            self.assertEqual(a['norm_mps'],b['norm_mps'])
            np.testing.assert_allclose(a['at_report_range_mps'],[10.,-2.],atol=.005)
            np.testing.assert_allclose(a['span_delta_mps'],[10.,-2.],atol=.005)

    def test_bad_report_range_changes_metric_residual(self):
        rate = fit(observations(),0.,1.)
        r = compare(rate,[0.,2400.,0.],[25.,0.,3.],2000.)
        np.testing.assert_allclose(r['at_report_range_mps'],[-5.,-.6],atol=.005)
        np.testing.assert_allclose(r['span_delta_mps'],[0.,0.],atol=.005)
        self.assertEqual(compare(rate,[0.,-2000.,0.],[0.,0.,0.])['status'],'outside_geometry')

    def test_wait_for_end_and_ignore_future_exposures(self):
        h = RayHistory()
        for t,o in observations():
            if t>.5:
                o['ray_enu'] = [1.,0.,0.]
            h.step(t,[o])
            if t<.5:
                self.assertEqual(h.at(8,0.,1.)['status'],'pending')
            if t==.5:
                first = h.at(8,0.,1.)
        self.assertEqual(first['available_s'],.5)
        self.assertEqual(first['rate_rad_s'],h.at(8,0.,1.)['rate_rad_s'])
        self.assertEqual(h.at(8,0.,1.)['available_s'],1.)
        with self.assertRaises(ValueError):
            h.step(1.,[])

    def test_gaps_identity_and_moving_origin(self):
        rows = observations()
        self.assertEqual(fit(rows[:24]+rows[36:],0.,1.)['status'],'broken_track')
        rows[30][1]['track'] = 3
        self.assertEqual(fit(rows,0.,1.)['status'],'broken_track')
        rows[30][1]['track'] = 8
        rows[30][1]['eye_enu'] = [1.,0.,0.]
        self.assertEqual(fit(rows,0.,1.)['status'],'moving_origin')
        self.assertEqual(fit([],0.,1.)['status'],'insufficient_history')

    def test_outlier_and_invalid_geometry(self):
        rows = observations()
        rows[23][1]['ray_enu'] = unit(np.array([200.,2000.,0.]))
        estimate = fit(rows,0.,1.)
        self.assertLess(compare(estimate,[0.,2000.,0.],[25.,0.,3.])['norm_mps'],.1)
        rows[23][1]['ray_enu'] = [0.,0.,0.]
        with self.assertRaises(ValueError):
            fit(rows,0.,1.)
