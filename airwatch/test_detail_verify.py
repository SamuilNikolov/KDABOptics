from unittest import TestCase

from .detail_verify import BINS,check,failures


class DetailVerificationTests(TestCase):
    def test_mismatched_diagnosis_rejected(self):
        detail = dict(dict.fromkeys(BINS,'0'),correct='250',missed='30',below_10='260',
                      frames='540',lost='20',gained='4')
        counts = dict(detail,projected='540',abstained='260')
        check(counts,detail)
        for k in ('correct','abstained','projected','missed','gained','lost'):
            with self.assertRaises(ValueError):
                check(dict(counts,**{k:'1'}),detail)
        with self.assertRaises(ValueError):
            check(counts,dict(detail,wrong_leader='1'))

    def test_age_includes_prior_unassigned_detection_and_resets(self):
        o = dict(track=3,model_scores={'DA42':.6,'DA62':.4},visual_model='DA42',retained=True)
        frames = [dict(frame=i,t=t,observations=[o]) for i,t in enumerate((5.,5.2,5.9))]
        original = [('missed',None,None)]*3
        probe = [original[0],('wrong',-.2,o),('wrong',-.2,o)]
        rows = list(failures(('DA62','departure','white'),'probe',frames,original,probe))
        self.assertEqual([r['age_s'] for r in rows],[.2,0.])
        self.assertEqual([r['relative_s'] for r in rows],[.2,.9])
        self.assertEqual(rows[1]['original'],'missed')
        self.assertEqual(rows[0]['call'],'retained')
        with self.assertRaises(ValueError):
            list(failures(('DA42','landing','white'),'probe',frames,original,probe))
        with self.assertRaises(ValueError):
            list(failures(('DA62','departure','white'),'probe',frames,original[:-1],probe))
