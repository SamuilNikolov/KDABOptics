import unittest

import numpy as np

from .sync_warning import evidence, hold, residual
from .turn_sync import Correction, unit
from .warning_study import switch
from .warning_recovery import recovery


class WarningTests(unittest.TestCase):
    def test_one_reacquisition(self):
        events=np.zeros(30,bool)
        events[[3,8,20]]=True
        x=switch(events,10)
        self.assertEqual(x.tolist(),[0]*3+[2]*10+[1]*17)
        self.assertEqual(recovery([1.,3.,22.,4.,np.nan,4.,1.,20.]),(2,4,True))
        self.assertEqual(recovery([20.,np.nan,3.]),(0,-1,False))
        self.assertEqual(recovery([np.nan,2.,4.]),(-1,-1,False))

    def test_support_and_prefix(self):
        t=np.arange(80)
        x=np.zeros(80)
        x[40:]=.1
        result=evidence(x,t,.01,'short4')
        self.assertTrue(np.isnan(result.score[:7]).all())
        self.assertFalse(result.warning[:40].any())
        self.assertTrue(result.warning[41:].all())
        np.testing.assert_allclose(result.score[:60],evidence(x[:60],t[:60],.01,'short4').score)
        self.assertTrue(np.isnan(evidence(x,t,.01,'long4').score[:22]).all())
        with self.assertRaises(ValueError):
            evidence(x,t,0.,'short4')

    def test_hold_restarts(self):
        warnings=np.array([False,True,False,True,False,False,False])
        self.assertEqual(hold(warnings,3).tolist(),[False,True,True,True,True,True,False])

    def test_geometry_and_missing(self):
        eyes=np.array([[0.,0.,0.],[200.,0.,20.]])
        pos=np.array([[500.,2500.,230.],[520.,2600.,230.]])
        a=unit(pos-eyes[0])
        b=unit(pos-eyes[1])
        c=Correction(0,'test',0.,0.)
        np.testing.assert_allclose(residual(eyes,a,b,c),0.,atol=1.e-12)
        b[0]=np.nan
        self.assertTrue(np.isnan(residual(eyes,a,b,c)[0]))
        b[1,0]=np.nan
        with self.assertRaises(ValueError):
            residual(eyes,a,b,c)


if __name__=='__main__':
    unittest.main()
