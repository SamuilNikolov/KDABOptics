import unittest

from .anchor_report import pair, summary, budgets
from .check_anchor import summary as check


def first(age,continuous,label='verified'):
    return dict(t=1.4,verified=label=='verified',bridge=label,
                age_s=age,continuous_s=continuous,only_history=False,
                unique_votes=2 if age==0. else 0,pre_anchor=False,signed=True,
                estimate_m=16.,current_m=25.,lower_m=7.,target_m=15.,
                error_m=1.,current_error_m=9.)


class AnchorReportTests(unittest.TestCase):
    def test_cost_of_requiring_both_votes_or_no_gap(self):
        controls = dict(case='noisy',method='fast',pre=10,verified=21,seen=29,
                        unique=10,early=False,first=None)
        data = []
        for item in (first(0.,0.),first(1.,None),first(2.,2.,'wrong'),first(None,None)):
            r = dict(controls,case='side25',first=item)
            data.append(list(pair([controls,r]))[1])
        stats = summary(data)
        self.assertEqual((stats['raw'],stats['paired'],stats['signed']),(4,3,3))
        self.assertEqual((stats['with_anchor'],stats['consecutive']),(2,1))
        self.assertEqual((stats['rolling_5m'],stats['instant_5m']),(3,0))
        check(dict(stats,profile='continuous',case='side25'),4)
        rows = {(a['clock'],a['limit_s']):a for a in budgets(data)}
        self.assertEqual(rows['age_s',1.]['signed'],2)
        self.assertEqual(rows['continuous_s',1.]['signed'],1)
        self.assertEqual(rows['age_s',2.]['wrong'],1)
        self.assertEqual(rows['age_s',1.]['wrong'],0)
        with self.assertRaises(ValueError):
            check(dict(stats,profile='continuous',case='side25',unknown=1),4)

    def test_unsupported_control_does_not_certify_silence(self):
        c = dict(case='noisy',method='peak',verified=0,early=False,first=None)
        _,candidate = pair([c,dict(c,case='side25',first=first(0.,0.),verified=40)])
        self.assertFalse(candidate['quiet'])
        self.assertFalse(candidate['paired'])
