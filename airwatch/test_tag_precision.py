import unittest
import numpy as np

from . import tag_precision_trials as study
from . import tag_precision_results as results


class TagTests(unittest.TestCase):
    def test_noise_draws_are_nested_and_one_sided(self):
        t = np.arange(5.)
        noise = np.array([-2.,-.5,0.,.5,2.])
        tail = np.array([False,False,True,False,True])
        z = study.tags(t,noise,-.15,tail)
        self.assertEqual(tuple(z),study.CASES)
        np.testing.assert_allclose(z['ms500']-t,10.*(z['ms50']-t))
        np.testing.assert_allclose(z['bias']-z['ms50'],-.15)
        np.testing.assert_allclose(z['tail']-z['ms50'],tail*.45)
        with self.assertRaises(ValueError):
            study.tags(t,noise[:4],-.15,tail)

    def test_both_comparisons_hold_denominators_fixed(self):
        r = {}
        cuts = {}
        for case in ('ms50','ms100'):
            for mode in ('fixed','matched'):
                n = np.ones(10,int)
                base = n*(mode=='matched')
                idx = case,'verified',mode
                r[idx] = dict(triplets=n,eligible=2*n,supported=n+base,within5=base,
                              new_within5=n+base,control=n*0,any_excess=n*0)
                cuts[idx] = 2.
        table = list(results.summarize(r,cuts))
        for row in table:
            self.assertEqual(row['endpoint_gain_pp'],50.)
            self.assertEqual(row['endpoint_gain_se'],0.)
            self.assertEqual(row['supported_ms50_pp'],0.)
            self.assertEqual(row['supported_fixed_pp'],50.*(row['calibration']=='matched'))

    def test_excluded_seed_ranges(self):
        name = study.clips('test')[0]
        self.assertTrue(10.<study.design('test',845004,name)[0]<65.)
        with self.assertRaises(ValueError):
            study.design('test',844008,name)
