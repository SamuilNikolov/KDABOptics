import unittest

from .check_depth_change import cell
from .depth_change_report import CASES, measurements, summarize


def exact(method):
    rows = []
    for name,(before,after,*_) in CASES.items():
        x = after if method=='absolute' else after-before
        fit = dict(estimate_m=x,noise_m=6.,clock_mps=200.,scale_m=800.)
        rows.append(dict(case=name,link='verified',reference={method:0.},
                         result=dict(estimates={method:fit})))
    return rows


class ContrastScoreTests(unittest.TestCase):
    def test_persistent_bias_controls_are_method_specific(self):
        for method in ('absolute','difference','ratio'):
            rows = list(measurements(dict(seed=0),exact(method),method,0.,.025))
            by = {r['case']:r for r in rows}
            self.assertEqual(by['constant150']['paired'],method=='absolute')
            self.assertEqual(by['anchored150']['paired'],method!='absolute')
            for r in rows:
                a = dict(summarize([r]),expected_magnitude=r['target'])
                cell(a,1,r['target'],r['quiet'])
                with self.assertRaises(ValueError):
                    cell(dict(a,covered=2),1,r['target'],r['quiet'])

    def test_no_paired_credit_with_unverified_anchor_control(self):
        data = exact('difference')
        data[0].update(link='unknown',reference=None)
        rows = list(measurements(dict(seed=0),data,'difference',.25,.025))
        by = {r['case']:r for r in rows}
        self.assertFalse(by['ground150']['paired'])
        self.assertTrue(by['side150']['paired'])
        self.assertFalse(by['step50']['sign'])
