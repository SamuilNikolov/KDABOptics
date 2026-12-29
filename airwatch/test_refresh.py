import unittest

from .refresh_summary import deltas,positions,radio,quantile
from .scale_votes import decide,longest


class ReleaseEvidence(unittest.TestCase):
    def test_release_totals(self):
        from .check_refresh import verify
        self.assertEqual(verify(),319)

    def test_two_view_vetoes(self):
        self.assertEqual(decide('DA62',None,36.,35.),('DA62',None,None,None))
        self.assertEqual(decide('B739','B739',36.,35.),('B739',)*4)
        self.assertEqual(decide('A320neo','B739',36.,35.),(None,)*4)
        self.assertEqual(decide(None,None,None,None),(None,)*4)

    def test_streak_breaks(self):
        r=dict(sha='a',aircraft='DA42',status='supported',raw='DA62')
        seq=[r,r,dict(r,status='missing'),r,dict(r,sha='b'),dict(r,sha='b')]
        self.assertEqual(longest(seq,'raw'),2)
        self.assertEqual(longest([r,dict(r,raw='C172P')],'raw'),1)

    def test_matched_only_and_tail(self):
        a=dict(status='supported',along_m=22.,vertical_m=3.,speed_mps=-2.,t_s=6.)
        missing=dict(status='missing')
        p=positions({},dict(x=a,y=dict(a,along_m=0.)),dict(x=missing,y=a))
        self.assertEqual((p['available'],p['gained'],p['gained_far'],p['paired']),(2,1,1,1))
        self.assertEqual((p['paired_mae_along_m'],p['ref_mae_along_m']),(0.,22.))
        self.assertEqual(p['mae_along_m'],11.)
        self.assertEqual(quantile([1.,3.,2.],.95),3.)
        self.assertIsNone(quantile([],.95))
        with self.assertRaises(ValueError):
            deltas({},dict(x=a),dict(y=a),bool)

    def test_failures_are_not_erased(self):
        a=dict(low_m=21.,high_m=30.,control='ahead',minus40='unresolved',
               plus40='ahead',support_code='unsupported')
        r=radio({},dict(x=a),dict(x=dict(low_m=None)))
        self.assertEqual((r['available'],r['paired'],r['outside_support'],r['false']),(1,0,1,1))
        self.assertIsNone(r['paired_mae_m'])
