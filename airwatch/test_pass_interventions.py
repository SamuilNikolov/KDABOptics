import unittest

import numpy as np

from .pass_interventions import CASES,inputs,spatial
from .pass_measurements import PROFILES,innovations,on_pass
from .test_analytic_pass import EXAMPLE
from .test_pass_measurements import FixtureRandom


class PassInterventionTests(unittest.TestCase):
    def test_truly_radial_and_horizontal_projections(self):
        s = on_pass(EXAMPLE,innovations(FixtureRandom()),PROFILES['nominal'])
        v = spatial(s,1)
        self.assertEqual(len(CASES),41)
        np.testing.assert_array_equal(spatial(s,-1),-v)
        np.testing.assert_array_equal(v[:,:80],0.)
        np.testing.assert_array_equal(v[0],0.)
        for i,(k,d) in enumerate(CASES):
            size = np.linalg.norm(v[i,80:],axis=1)
            np.testing.assert_allclose(size,s.t[80:]*d if k=='ramp' else d)
        np.testing.assert_allclose(np.cross(v[CASES.index(('radial',150))],s.ray),0.,atol=1.e-10)
        self.assertEqual(v[CASES.index(('sloped',25)),80,2],15.)
        self.assertEqual(v[CASES.index(('forward',25)),80,2],0.)
        self.assertGreater(np.linalg.norm(np.cross(v[CASES.index(('forward',25)),80],s.ray[80])),1.)

    def test_only_report_changes(self):
        s = on_pass(EXAMPLE,innovations(FixtureRandom()),PROFILES['combined'])
        d = spatial(s,-1)
        a,b = (inputs(s,d,v) for v in (0,200))
        self.assertEqual(set(vars(b)),{'stamps','rays','reports'})
        np.testing.assert_array_equal(a.stamps,b.stamps)
        np.testing.assert_array_equal(a.rays,b.rays)
        self.assertFalse(np.array_equal(a.rays,s.ray))
        np.testing.assert_array_equal(a.reports[:,:80],b.reports[:,:80])
        np.testing.assert_allclose(b.reports-b.reports[0],d,atol=1.e-9)
        np.testing.assert_allclose(b.reports[0,80:]-a.reports[0,80:],
                                   s.delayed[80:]-s.points[80:],atol=1.e-9)
        with self.assertRaises(ValueError):
            inputs(s,d,100)
