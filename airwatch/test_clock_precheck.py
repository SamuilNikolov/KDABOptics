import unittest

import numpy as np

from .clock_precheck import Correction,outcome,trial,verify_reference
from .freshness import Fix


class PrecheckTests(unittest.TestCase):
    def test_reference(self):
        row = dict(fraction=.1,case='step',lag_s=.5,clock='noise100',arm='control',method='late',
                   n=180,no_candidate=80,too_few_stamps=2,released=10,paired='',within5='')
        verify_reference([row],[{k:str(v) for k,v in row.items()}])
        for baseline in ([],[row,row],[dict(row,released=11)]):
            with self.assertRaises(ValueError):
                verify_reference([row],baseline)

    def test_no_event(self):
        empty = dict.fromkeys(('0','1','-1'))
        result = outcome(empty,{})
        self.assertEqual(result.sum(),3)
        self.assertTrue(result[:,0].all())

    def test_measurement(self):
        fix = Fix(5.,5.4,(1.,2.,3.),.6,(20.,30.,10.))
        rule = Correction('raw')
        new = rule.apply(fix,4.5)
        self.assertEqual(new.point,(11.,17.,8.))
        self.assertEqual(new.arrival,fix.arrival)
        self.assertEqual(new.t,fix.t)
        self.assertEqual(new.speed,fix.speed)
        self.assertIs(rule.apply(fix,4.5),fix)
        rule = Correction('raw')
        self.assertIs(rule.apply(fix,np.nan),fix)

    def test_filters(self):
        for mode,expected in [('raw',[.25,.25,.25,.75,.75]),
                              ('median',[.25,.25,.25,.25,.75]),
                              ('center',[0.,0.,0.,.5,.5])]:
            rule = Correction(mode)
            values = [rule.shift(t,t-offset) for t,offset in enumerate([.25,.25,.25,.75,.75])]
            np.testing.assert_allclose(values,expected)
        self.assertEqual(Correction('median').shift(1.,np.nan),0.)
        with self.assertRaises(ValueError):
            Correction('x')

    def test_real_triplets(self):
        entries = dict(trial(7500000,.1,lambda:False))
        self.assertIn((.1,'step',.5,'independent','late'),entries)
        self.assertIn((.1,'step',.5,'independent','raw'),entries)
        for result in entries.values():
            self.assertEqual(result.shape,(3,5))
            self.assertFalse(np.any(result[:,0]&result[:,2]))
            self.assertFalse(np.any(result[:,4]>result[:,3]))
        with self.assertRaises(InterruptedError):
            next(trial(7500000,.1,lambda:True))
