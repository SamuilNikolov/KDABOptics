from itertools import product
import unittest

from . import noise_report as report


class NoiseArchiveTests(unittest.TestCase):
    def test_untouched_levels(self):
        releases = {1:(.9,2,None),2:(None,0,None)}
        v = report.evaluate(releases,lambda *args:self.fail('estimator called'))
        rows = list(report.score(releases,v,{1:(True,6.,True,None),2:(True,None,False,None)}))
        self.assertEqual(len(rows),2)
        self.assertTrue(all(x==(6.,True) for x in rows[0][-1].values()))
        self.assertTrue(all(x==(None,False) for x in rows[1][-1].values()))

    def test_fixed_baselines(self):
        keys = [(p,h,a,b) for p,h,(a,b) in product(
            report.prior.original.PROFILES,report.prior.original.DELAYS,report.prior.CASES)]
        methods = {k:(5.,True) for k in report.fit.METHODS}
        methods['best'] = (5.01,True)
        runs = [(k,True,1.,3,methods) for k in keys]
        data = list(report.archive.summary((f,runs) for f in ('circuit','maneuver')))
        old = [dict(r) for r in data if r['method'] in ('linked','mixture')]
        self.assertEqual(report.reconcile(data,old),1152)
        with self.assertRaises(ValueError):
            report.reconcile(data+data[:1],old)
        old[0]['error_p95'] = 90.
        with self.assertRaises(ValueError):
            report.reconcile(data,old)
