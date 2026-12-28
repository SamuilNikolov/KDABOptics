import unittest

from .check_weather_grid import check,check_pair,PAIRS,SHARED
from .passage_sensitivity import summarize,totals,validate


class WeatherEvidence(unittest.TestCase):
    def test_published(self):
        self.assertEqual(check(),380)
        self.assertEqual(validate(),70)

    def test_perturbed_pair_detected(self):
        left=dict(scheduled=12,draws=256,positions=1,correct=1,plus40=1,minus40=1)
        row=dict(scheduled=12,draws=256)
        for name in PAIRS:
            n=12 if name in ('positions','correct') else 256
            for suffix,x in [('both',1),('lost',0),('gained',0),('neither',n-1)]:
                row[name+'_'+suffix]=x
        row.update({k:0. for k in SHARED})
        check_pair(row,left,left)
        for name,x in [('positions_both',0),('plus40_gained',1),('before_mae_along_m',None)]:
            with self.assertRaises(ValueError):
                check_pair({**row,name:x},left,left)

    def test_two_views_do_not_double_the_passage_weight(self):
        full,details=summarize({'same':[(12,0.,1200.),(12,0.,1200.)],'other':[(12,1200.,0.)]})
        self.assertEqual(full['delta'],0.)
        self.assertEqual(full['pooled_after'],66.66667)
        self.assertEqual(full['lower_without_one'],-100.)
        self.assertEqual(full['upper_without_one'],100.)
        self.assertEqual(details[0]['support'],24)

    def test_conditional_error_excludes_unobserved_passage(self):
        full,details=summarize({'a':[(2,4.,8.)],'b':[(0,0.,0.)]})
        self.assertEqual((full['contributing'],full['no_support'],full['delta']),(1,1,2.))
        self.assertIsNone(full['upper_without_one'])
        self.assertIsNone(details[0]['without_passage'])
        self.assertIsNone(details[1]['delta'])
        self.assertEqual(details[1]['without_passage'],2.)
        empty,_=summarize({'b':[(0,0.,0.)]})
        self.assertIsNone(empty['pooled_before'])
        self.assertIsNone(empty['delta'])

    def test_errors_weighted_only_by_common_samples(self):
        row=dict(positions_both=2,before_mae_along_m=3.,after_mae_along_m=4.)
        self.assertEqual(totals(row,'along_m'),(2,6.,8.))

    def test_paired_joint_outcomes(self):
        row=dict(plus40_both=90,plus40_lost=1,plus40_gained=3,draws=256)
        self.assertEqual(totals(row,'plus40'),(256,9100,9300))
