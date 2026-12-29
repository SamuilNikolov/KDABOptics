import unittest

import numpy as np

from .sync_refresh import MODES, plan, update
from .turn_sync import Correction, spin, unit


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.eyes=np.array([[0.,0.,0.],[20.,200.,35.]])
        self.prior=Correction(0,'prior',.02,.01)
        t=np.arange(601)/30.
        self.xyz=np.column_stack((900.+50.*t,200.+t*t,250.+.8*t))
        self.u=unit(self.xyz-self.eyes[0])
        self.v=spin(unit(self.xyz-self.eyes[1]),-.01)

    def test_identical_prefix(self):
        for mode in MODES:
            def first(v):
                return list(plan(self.eyes,self.u,v,self.prior,360,390,238,mode))
            v=self.v.copy()
            v[360:]=np.nan
            self.assertEqual(first(v)[0],first(self.v)[0])
            if mode in ('prefix','reuse','raw'):
                self.assertEqual(first(v),first(self.v))

    def test_preserve_yaw_after_reset(self):
        out=update(self.eyes,self.u,self.v,self.prior)
        self.assertEqual(out.reason,'accepted')
        self.assertAlmostEqual(out.age_s,0.,places=8)
        self.assertEqual(out.heading_deg,self.prior.heading_deg)
        for interval in (60,120):
            r=update(self.eyes,self.u[-interval:],self.v[-interval:],self.prior,2.)
            self.assertAlmostEqual(r.age_s,0.,places=8)

    def test_short_fallback(self):
        self.u[:]=np.nan
        c=update(self.eyes,self.u,self.v,self.prior)
        self.assertEqual(c.reason,'short')
        self.assertEqual((c.age_s,c.heading_deg),(.02,.01))
        with self.assertRaises(ValueError):
            list(plan(self.eyes,self.u,self.v,self.prior,80,100,79,'roll4'))


if __name__=='__main__':
    unittest.main()
