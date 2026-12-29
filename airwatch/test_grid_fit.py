import unittest

import numpy as np

from .grid_fit import fit_slots, window
from .stereo_stream import causal


class GridFitTests(unittest.TestCase):
    def test_two_seconds_inclusive(self):
        slots=np.arange(140,dtype=np.uint32)
        points=np.zeros((len(slots),3))
        points[72,0]=3.
        dt,x=window(slots,points,132)
        self.assertEqual(len(dt),61)
        self.assertEqual(dt[0],-2.)
        self.assertEqual(x[0,0],3.)
        self.assertLess(72/30.-132/30.,-2.)
        self.assertNotEqual(fit_slots(slots,points,132)[0,0],0.)

    def test_exact_three_frame_age(self):
        slots=np.arange(41,85)
        points=np.column_stack([slots,np.zeros((len(slots),2))])
        self.assertIsNone(causal(slots/30.,points,87/30.))
        np.testing.assert_allclose(fit_slots(slots,points,87)[:,0],[87.,30.],atol=1.e-8)
        self.assertIsNone(fit_slots(slots[:-1],points[:-1],87))

    def test_offset_invariance_and_future(self):
        slots=np.arange(80)
        x=np.column_stack([slots,np.zeros((len(slots),2))])
        x[61:]=np.nan
        for offset in [0,72,10**6,2**54]:
            np.testing.assert_allclose(fit_slots(slots+offset,x,60+offset)[:,0],[60.,30.],atol=1.e-8)
        with self.assertRaises(ValueError):
            fit_slots(slots,x,61)

    def test_invalid_slots(self):
        for slots in [[0,0],[0.,1.],[-1,0],[5,3]]:
            with self.assertRaises(ValueError):
                window(slots,np.zeros((2,3)),4)
        self.assertIsNone(fit_slots(np.array([],int),np.empty((0,3)),5))


if __name__=='__main__':
    unittest.main()
