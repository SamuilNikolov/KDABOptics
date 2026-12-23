import unittest

from . import age_budget as ab


class AgeBudgetTests(unittest.TestCase):
    def test_direction_and_failures(self):
        v = {0:(4.,False),1:(5.,True),2:(5.001,True)}
        self.assertEqual(ab.mask(True,2.,v,v),(6,2))
        for quiet,t in [(True,2.01),(False,1.),(True,None)]:
            self.assertEqual(ab.mask(quiet,t,v,v),(0,0))

    def fixture(self):
        bank = ab.lag.assumptions(0)
        records = []
        for center in (-25,25):
            errors = {h:(abs(h-center)/5., True) for h in bank}
            records.append((('nominal',0,'vertical',25),True,1.,1,errors,.7))
        data = list(ab.patterns([('circuit',records)]))
        reference = [dict(family='circuit',profile='nominal',axis='vertical',size=25,
                          delay_ms=0,assumed_ms=h,stations=2,prompt=2,
                          accurate=int(-50<=h<=0)+int(0<=h<=50)) for h in bank]
        return data,reference

    def test_different_pairs_same_marginal(self):
        data,ref = self.fixture()
        q = ab.summary(data,ref)
        self.assertEqual(len(q),4)
        self.assertEqual([q[0][k] for k in ('accurate_exact','accurate_low','accurate_high',
                                             'accurate_both','lost')],[2,1,1,0,2])
        self.assertTrue(all(r['prompt_both']==2 for r in q))

    def test_tamper(self):
        data,ref = self.fixture()
        for mask in (-1,5,256):
            with self.assertRaises(ValueError):
                ab.summary([dict(data[0],accurate=mask),data[1]],ref)
        for r in [ref[:-1],ref+[ref[0]],[dict(x,prompt=1) for x in ref]]:
            with self.assertRaises(ValueError):
                ab.summary(data,r)

    def test_real_archive(self):
        self.assertEqual(ab.audit(),48960)
