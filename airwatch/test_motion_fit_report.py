from itertools import product
import unittest

from . import motion_fit_report as report


class MotionArchiveTests(unittest.TestCase):
    def setUp(self):
        keys = [(p,h,a,b) for p,h,(a,b) in product(
            report.prior.original.PROFILES,report.prior.original.DELAYS,report.prior.CASES)]
        methods = {k:(5.,True) for k in report.fit.METHODS}
        methods['marginal'] = (5.01,True)
        runs = [(k,True,1.,3,methods,.5) for k in keys]
        self.data = list(report.summary((f,runs) for f in ('circuit','maneuver')))
        self.old = [dict(r) for r in self.data if r['method'] in ('linked','aligned_average')]
        self.test_row = next(r for r in self.data if r['method']=='marginal')

    def test_frozen_references(self):
        self.assertEqual(report.reconcile(self.data,self.old),1008)
        with self.assertRaises(ValueError):
            report.reconcile(self.data+self.data[:1],self.old)
        for row in self.old[:2]:
            self.assertIn(row['method'],('aligned_average','linked'))
            row['error_p95'] = 90.
            with self.assertRaises(ValueError):
                report.reconcile(self.data,self.old)
            row['error_p95'] = 5.

    def test_paired_changes(self):
        self.assertEqual(self.test_row['removed'],1)
        self.test_row['removed'] = 0
        with self.assertRaises(ValueError):
            report.reconcile(self.data,self.old)

    def test_weight_consistency(self):
        self.test_row['weight_p50'] = .03
        with self.assertRaises(ValueError):
            report.reconcile(self.data,self.old)
