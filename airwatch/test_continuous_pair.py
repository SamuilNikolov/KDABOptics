import unittest
from .continuous_pair import MODES,screen
from .check_anchor_comparison import ROOT,table


def raw(i,t,x=10,d=100,score=.85):
    return (i,t,x,0,x+d,0,score,24,'observed',d)


class TestContinuousPair(unittest.TestCase):
    def test_short_interval(self):
        seq=[raw(0,0),raw(1,.1,x=62),raw(2,.2,d=126),raw(3,.3,d=80)]
        def states(policy):
            return [r[-2] for r in screen(seq,policy)]
        self.assertEqual(states('restart_only'),['accepted']*4)
        self.assertEqual(states('motion'),['accepted','moved','jump','accepted'])
        self.assertEqual(states('scale'),['accepted','accepted','jump','accepted'])

    def test_rejected_match_does_not_renew_timer(self):
        seq=[raw(0,0),raw(1,.9,score=.79),raw(2,1.1),raw(3,1.2),raw(4,1.3)]
        gate=list(screen(seq,'score80'))
        self.assertEqual([r[-2] for r in gate],['accepted','weak_score','pending','pending','restarted'])
        self.assertEqual(gate[-1][1],1.3)
        self.assertEqual(list(screen(seq[:3],'score80')),gate[:3])

    def test_matched_counts(self):
        before=table(ROOT/'relock_transfer.csv',('region','scene','method'))
        data=table(ROOT/'continuous_pair.csv',('region','scene','policy'))
        self.assertEqual(len(data),24)
        for region in ('central','entire'):
            for scene in ('natural','masked'):
                ref=before[region,scene,'ratio125']
                for policy in MODES:
                    r=data[region,scene,policy]
                    self.assertEqual(r['scheduled'],ref['scheduled'])
                    self.assertEqual(r['issued'],r['both']+r['wrong']+r['uncertain'])
                    self.assertEqual(r['scheduled'],r['issued']+sum(r[k] for k in
                       ('absent','ambiguous','weak','masked','weak_score','jump','moved','pending','scale_rejected')))
                    for k in ('both','wrong','uncertain'):
                        self.assertEqual(r[k],ref[k]+r['new_'+k]-r['lost_'+k])
                        self.assertLessEqual(r['lost_'+k],ref[k])
                        self.assertLessEqual(r['new_'+k],r[k])
                    if policy=='restart_only':
                        self.assertEqual(r['issued'],ref['emitted'])
                        self.assertEqual(r['restarts'],ref['restarted'])
