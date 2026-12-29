import unittest
import numpy as np

from .age_faults import FAULTS,changes,intervals
from .independent_votes import apply
from .rolling_evidence import N,PRE,CHANGE


class AgeFaultTests(unittest.TestCase):
    def test_schedule(self):
        extra=np.zeros((2,N))
        extra[0,CHANGE::2]=.5
        mods=changes(extra)
        self.assertEqual(tuple(mods),FAULTS)
        for x in mods.values():
            self.assertTrue((x[:,:CHANGE]==0).all())
        np.testing.assert_array_equal(mods['share50'],-extra/2.)
        self.assertTrue(np.isnan(mods['gap3'][:,CHANGE:CHANGE+3]).all())
        self.assertEqual(np.isnan(mods['gap3']).sum(),6)
        self.assertEqual(np.isnan(mods['outage']).sum(),14)
        self.assertEqual(np.count_nonzero(mods['first_short500']),2)
        extra[0,0]=1
        with self.assertRaises(ValueError):
            changes(extra)

    def test_false_direction_and_loss(self):
        extra=np.zeros((1,N))
        extra[:,CHANGE:]=.5
        report=-60.*extra
        speed=np.full_like(extra,60.)
        seen=np.ones_like(extra,bool)
        def current(fault):
            age=extra+changes(extra)[fault]
            b=intervals(report,0.*speed,speed,0.*speed,age)
            return apply(b,seen,'pair3')[0,1,0,PRE:]
        np.testing.assert_array_equal(current('clean'),np.zeros(7))
        np.testing.assert_array_equal(current('shared'),[2,-1,-1,-1,-1,-1,-1])
        np.testing.assert_array_equal(current('outage'),np.full(7,3))
        np.testing.assert_array_equal(current('gap3'),[3,3,3,2,0,0,0])
        np.testing.assert_array_equal(current('first_short500'),[2,2,0,0,0,0,0])

    def test_signed_projection(self):
        zero=np.zeros((1,N))
        speed=np.full_like(zero,40.)
        for fault,expected in [('short100',-4.),('long250',10.)]:
            tag=changes(zero)[fault].copy()
            tag[0,-1]=np.nan
            b=intervals(zero,zero,speed,zero,tag)
            self.assertAlmostEqual(b[0,CHANGE].mean(),expected)
            self.assertTrue(np.isnan(b[0,-1]).all())


if __name__=='__main__':
    unittest.main()
