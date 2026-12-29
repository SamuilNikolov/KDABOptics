import unittest

import numpy as np

from .freshness_cases import compare, schedules
from .freshness_cases_report import stats
from .rolling_evidence import N,CHANGE


class CasesTests(unittest.TestCase):
    def test_paired_schedules(self):
        a=schedules(30)
        self.assertEqual(len(a),25)
        for (shape,ms),x in a.items():
            self.assertFalse(x[:,:CHANGE].any())
            self.assertTrue((x<=ms*.001).all())
        np.testing.assert_array_equal(a['bursty',1000]/2.,a['bursty',500])
        np.testing.assert_array_equal(a['bursty',1000],schedules(30)['bursty',1000])
        self.assertEqual(a['pulse',750][0].sum(),.75)
        self.assertEqual(a['ramp',500][0,-1],.5)

    def test_missing_independent_reading(self):
        z=np.zeros((1,N))
        mask=z.astype(bool)
        mask[0,0]=True
        def bounds(clock):
            return compare(z-15.,z,z+30.,z,z,z+.5,z,mask,clock)
        b=bounds('independent_only')
        self.assertTrue(np.isnan(b[0,1:]).all())
        self.assertEqual(stats(b)['reports'],0)
        np.testing.assert_allclose(bounds('verified')[0,0],[-2.1,2.1])
        np.testing.assert_allclose(bounds('shared')[0,0],[-17.1,-12.9])
        self.assertAlmostEqual(stats(bounds('bounded'))['width_m'],34.2)

    def test_inside_is_not_the_same_as_covered(self):
        b=np.full((1,N,2),4.)
        self.assertEqual(stats(b)['covers'],0)
        b[0,6,0]=np.nan
        with self.assertRaises(ValueError):
            stats(b)


if __name__=='__main__':
    unittest.main()
