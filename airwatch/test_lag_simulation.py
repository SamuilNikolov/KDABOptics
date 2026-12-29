import unittest

import numpy as np

from .lag_simulation import reports,randomize,DRAWS
from .lag_motion import RECEIPTS


class LagSimulationTests(unittest.TestCase):
    def test_fixed_and_rotating_offsets(self):
        theta=np.arange(161)*.01
        v=np.stack((np.cos(theta),np.sin(theta),np.zeros_like(theta)),-1)
        x=np.stack((np.cumsum(v,axis=0),v*10.),1)
        j,k,e=randomize(1)
        a,b,c=randomize(1)
        for left,right in zip((j,k,e),(a,b,c),strict=True):
            np.testing.assert_array_equal(left,right)
        j[:]=0.
        z,_=reports(x,5,'control',j,e)
        base,s=reports(x,5,'fixed_back',j,e)
        np.testing.assert_allclose(s[:,:,0,0],-25*np.cos(.8))
        np.testing.assert_allclose(base[:,:,1],z[:,:,1])
        y,h=reports(x,5,'along_forward',j,e)
        w,d=reports(x,5,'tied_forward',j,e)
        np.testing.assert_allclose(y[:,:,0],w[:,:,0])
        np.testing.assert_allclose(h[:,:,1],0.)
        np.testing.assert_allclose(np.linalg.norm(d[:,:,1],axis=-1),2.5,atol=.001)
        np.testing.assert_allclose(z[0]-e[0],x[RECEIPTS-5,:,:2],atol=1.e-10)
        self.assertEqual(k.shape,(DRAWS,len(RECEIPTS)))


if __name__=='__main__':
    unittest.main()
