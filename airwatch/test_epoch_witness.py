import unittest
import numpy as np

from .source_window import infer
from .epoch_witness import secondary
from .check_epoch_witness import check


class TestEpochWitness(unittest.TestCase):
    def apply(self,offsets,policy='one',missing=None,position=0.):
        x=np.zeros((1,5))
        ok=np.ones_like(x,bool)
        if missing is not None:
            ok[0,missing]=False
        return infer(x+position,x+40,ok,x,x,np.array([offsets],float),.05,policy)

    def test_no_tags_and_minimum(self):
        for k in ('one','two','tagged'):
            out=self.apply([np.nan]*5,k)
            self.assertEqual(out.status[0],1)
            self.assertTrue(np.isnan(out.lower_m[0]))
        out=self.apply([np.nan]*5,'reserve')
        self.assertAlmostEqual(out.lower_m[0],-2.8)
        self.assertAlmostEqual(out.upper_m[0],42.8)
        for policy,n in [('one',1),('two',2),('tagged',3)]:
            for actual in (n,n-1):
                self.assertEqual(self.apply([.5]*actual+[np.nan]*(5-actual),policy).status[0],
                                 int(actual<n))

    def test_inconsistent_and_ignored_tags(self):
        z=[0.,0.,.5,.5,.5]
        self.assertEqual(self.apply(z).status[0],2)
        self.assertEqual(self.apply(z,'tagged').status[0],0)
        self.assertEqual(self.apply(z,missing=[0,1]).status[0],0)
        with self.assertRaises(ValueError):
            self.apply(z,missing=[0,1,2])

    def test_clock_blind_to_position(self):
        tags=[.38,.48,.52,np.nan,np.nan]
        a,b=(self.apply(tags,position=d) for d in (0,80))
        for result in (a,b):
            self.assertAlmostEqual(result.correction_min_s[0],.42)
            self.assertAlmostEqual(result.correction_max_s[0],.48)
        self.assertAlmostEqual((b.lower_m-a.lower_m)[0],80.)

    def test_shared_source(self):
        z=np.zeros((2,5))
        np.testing.assert_array_equal(secondary(z,z+.5,z,z,'shared'),z)
        np.testing.assert_array_equal(secondary(z,z+.5,z,z,'fine'),z+.5)
        self.assertTrue(np.isnan(secondary(z,z+.5,z,z,'sparse')).all())
        self.assertEqual(np.isfinite(secondary(z,z+.5,z,z,'cut')).sum(),4)

    def test_tables(self):
        self.assertEqual(check(),1008)
