import unittest

import numpy as np

from . import endpoint_fit as e
from . import endpoint_trials as trial
from .rebound import fit
from .test_rebound import track


class EndpointTests(unittest.TestCase):
    def test_reconstruct_original_at_archival_precision(self):
        x = track(50.,0.)
        noise = np.random.default_rng(7)
        x[:,3:6] += noise.normal(0.,3.,(12,3))
        x[:,6:9] += noise.normal(0.,.4,(12,3))
        for n in range(5,13):
            steps = e.fit(x[None,:n])
            self.assertEqual(tuple(steps),e.RULES)
            self.assertAlmostEqual(steps['interior'][0],fit(x[:n])[0,0],places=7)

    def test_change_at_either_endpoint(self):
        for i,method in ((1,'first'),(11,'last')):
            x = track(0.,0.)
            x[i:,3] += 100.
            values = e.fit(x[None])
            self.assertLess(abs(values[method][0]-100.),5.)
            self.assertLess(abs(values['both'][0]-100.),5.)
            self.assertAlmostEqual(values['flat'][0],100.,places=5)
            self.assertAlmostEqual(values['sum'][0],100.)
            self.assertGreater(abs(values['interior'][0]-100.),20.)

    def test_only_current_link_is_used(self):
        x = np.vstack((track(20.,0.),track(-15.,0.)))
        selected = np.zeros(24,bool)
        selected[[6,18]] = True
        a = e.estimates(x,np.array([12,12]),selected)
        x[:12,3] += 400.
        x[19:,3] += 600.
        b = e.estimates(x,np.array([12,12]),selected)
        for k in e.RULES:
            self.assertAlmostEqual(a[k][18],b[k][18])
            self.assertTrue((b[k][~selected]==0.).all())
        x[15,1] = 1.
        with self.assertRaises(ValueError):
            e.estimates(x,np.array([12,12]),selected)

    def test_invalid_support_and_opposite_direction(self):
        with self.assertRaises(ValueError):
            e.fit(track(30.,0.)[None,:4])
        x = track(30.,0.)
        x[7,2] -= 2.
        with self.assertRaises(ValueError):
            e.fit(x[None])
        out = e.constrain({'a':np.array([30.,25.,-20.,10.])},np.array([-15.,18.,-17.,0.]))
        np.testing.assert_equal(out['a'],[-15.,25.,-20.,0.])

    def test_test_split_is_distinct(self):
        with self.assertRaises(ValueError):
            trial.design('test',840000,trial.clips('test')[0])
        self.assertEqual(len(set(trial.CASES)),9)
