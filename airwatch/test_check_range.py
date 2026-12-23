from itertools import product
import unittest

from .check_range import ANALYZERS,CASES,HALVES,METHODS,PARTS,RULES,WIDTHS,counts,reconcile


def panel():
    for s,w,a,h,m,r,c in product(('all',*PARTS[0],*PARTS[1]),WIDTHS,ANALYZERS,HALVES,METHODS,RULES,CASES):
        v = 20 if s=='all' else 10
        yield dict(scope=s,width=w,analyzer=a,half=h,method=m,rule=r,case=c,
                   views=v,trajectories=v//5,windows=v*12,unavailable=v*12,quiet=v*12)


class CheckRangeTests(unittest.TestCase):
    def test_coverage_and_subgroups(self):
        summary = list(panel())
        self.assertEqual(reconcile(summary,12),120960)
        with self.assertRaises(ValueError):
            reconcile(summary[1:],12)
        with self.assertRaises(ValueError):
            reconcile(summary+[summary[-1]],12)
        summary[0]['unavailable'] -= 1
        with self.assertRaises(ValueError):
            reconcile(summary,12)

    def test_missing_peak_and_bad_controls(self):
        row = next(panel())
        row['alerts'] = 1
        with self.assertRaises(ValueError):
            counts(row,12)
        row.update(case='radial100',rule='joint',known=1,common=1,paired=1,
                   known_alerts=1,verified=1,localized=1,unavailable=239)
        for metric in ('delay_s','first_error_m','known_error_m'):
            row[metric+'_n'] = 1
            row[metric+'_p50'] = row[metric+'_p95'] = .8
        with self.assertRaises(ValueError):
            counts(row,12)
        row.update(peak_error_m_n=1,peak_error_m_p50=.2,peak_error_m_p95=.2)
        self.assertEqual(counts(row,12)['paired'],1)
