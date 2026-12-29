import unittest
import numpy as np

from .pixel_clock import GRID,RECEIPTS,Signals,corrections,evaluate,optical,simulate,windows


class PixelClockTests(unittest.TestCase):
    def setUp(self):
        self.x=np.zeros((131,6))
        self.x[:,0]=50.*GRID
        self.x[:,2]=3.*GRID
        self.x[:,3]=50.
        self.x[:,5]=3.
        self.mask=np.ones((2,12),bool)

    def test_exact_and_missing(self):
        x=self.x.copy()
        x[16]=np.nan
        age=np.zeros((2,12))
        age[1,0]=-.02
        age[1,-1]=-.5
        y,c=optical(x,age,self.mask)
        self.assertEqual(c[0,0],0)
        self.assertEqual(c[1,0],4)
        self.assertEqual(c[1,-1],0)
        self.assertEqual(y[1,-1,0],725.)
        age[0,-1]=-.501
        age[1,0]=np.nan
        _,c=optical(x,age,self.mask)
        self.assertEqual(c[0,-1],3)
        self.assertEqual(c[1,0],2)

    def test_false_direction_and_observed_age(self):
        z=np.zeros_like(self.mask,float)
        signals=Signals(z,self.mask,z,np.zeros((2,12,4)))
        radio,direction=simulate(self.x,signals,.5)
        choices=corrections(np.full(2,.5),np.full_like(z,.5))
        uncorrected,_=optical(self.x,choices['shared'],self.mask)
        corrected,_=optical(self.x,choices['strict'],self.mask)
        np.testing.assert_allclose(corrected,radio)
        self.assertTrue((corrected[:,:,0]==(RECEIPTS-1.)*50.).all())
        result=evaluate(windows(radio-uncorrected,self.mask),windows(direction,self.mask))
        self.assertTrue(result['false'].all())
        self.assertFalse(result['forward'].any())

    def test_support_and_loss(self):
        self.mask[0,:3]=False
        self.mask[1,4:6]=False
        values,code=optical(self.x,np.zeros((2,12)),self.mask)
        np.testing.assert_array_equal(code==1,~self.mask)
        result=windows(values,self.mask)
        self.assertTrue(np.isnan(result[0]).all())
        self.assertEqual(np.isfinite(result[:,0]).sum(),5)
        self.assertAlmostEqual(result[4,0],475.)
        with self.assertRaises(ValueError):
            optical(self.x,np.zeros((2,12)),self.mask.astype(int))


if __name__=='__main__':
    unittest.main()
