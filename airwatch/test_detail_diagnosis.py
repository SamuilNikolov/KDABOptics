from unittest import TestCase

from .detail_diagnosis import evidence,paired


def sample(a,b,call=None):
    rest = (1-a-b)/3
    return dict(visual_model=call,model=call,candidate='DA42' if a>b else 'DA62',
                model_scores=dict(DA42=a,DA62=b,C172P=rest,A320neo=rest,B739=rest),
                center_px=[30.,20.],width_px=125.)


class EvidenceTests(TestCase):
    def test_withheld_categories(self):
        for a,b,label in [(.42,.48,'wrong_leader'),(.38,.36,'weak_top'),(.46,.41,'below_10'),
                          (.52,.37,'below_18'),(.57,.33,'other_gate')]:
            reason,gap = evidence('DA42',sample(a,b))
            self.assertEqual(label,reason)
            self.assertAlmostEqual(gap,a-b)
        self.assertEqual(evidence('DA42',None),('missed',None))
        o = sample(.3,.4)
        o['candidate'] = None
        o['model_scores'] = dict.fromkeys(o['model_scores'],0)
        self.assertEqual(evidence('DA42',o),('no_leader',None))

    def test_paired_losses_and_recovery(self):
        def entry(o):
            return (*evidence('DA42',o),o)
        a = entry(sample(.62,.28,'DA42'))
        b = entry(sample(.37,.53))
        c = entry(sample(.28,.62,'DA62'))
        m = entry(None)
        data = paired([a,a,m,a],[b,c,a,m])
        self.assertEqual((data['gained'],data['lost'],data['paired_scores']),(1,3,2))
        self.assertEqual((data['lost_wrong_leader'],data['lost_wrong'],data['lost_missed']),(1,1,1))
        self.assertEqual(data['leader_changed'],2)
        self.assertAlmostEqual(data['gap_change'],-.59)
        self.assertIsNone(paired([m],[m])['signed_gap_after'])
        with self.assertRaises(ValueError):
            paired([m,a],[m])

    def test_checks_scores_and_published_type(self):
        for change in [dict(candidate='DA62'),dict(visual_model='DA42'),dict(candidate=None)]:
            with self.assertRaises(ValueError):
                evidence('DA42',dict(sample(.55,.35),**change))
        for a in (float('nan'),1.2):
            with self.assertRaises(ValueError):
                evidence('DA42',sample(a,.35))
