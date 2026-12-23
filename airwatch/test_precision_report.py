from itertools import product
import unittest

from . import precision_report as report


class ArchiveTests(unittest.TestCase):
    def test_signed_and_missed(self):
        methods = {k:(None,False) for k in report.precision.METHODS}
        for _,r,e in report.score(True,None,0,methods):
            self.assertFalse(r['signed'])
            self.assertIsNone(e)
        methods = {k:(6.,True) for k in methods}
        methods['steady'] = 4.,True
        kept = {k:r for k,r,_ in report.score(True,1.9,1,methods)}
        self.assertTrue(kept['steady']['gained'])
        self.assertFalse(kept['linked']['accurate'])
        self.assertFalse(any(r['gained'] for _,r,_ in report.score(False,1.9,1,methods)))

    def test_grid(self):
        methods = {k:(5.,True) for k in report.precision.METHODS}
        methods['replacement'] = (5.1,True)
        keys = [(p,d,a,s) for p,d,(a,s) in product(
            report.original.PROFILES,report.original.DELAYS,report.CASES)]
        runs = [(k,True,1.,3,methods) for k in keys]
        data = list(report.summary((f,runs) for f in ('circuit','maneuver')))
        ref = {(r['family'],r['profile'],r['delay_ms'],r['axis'],r['size']):r
               for r in data if r['method']=='linked'}
        self.assertEqual(report.reconcile(data,ref),720)
        data[-1]['lost'] = 2
        with self.assertRaises(ValueError):
            report.reconcile(data,ref)
