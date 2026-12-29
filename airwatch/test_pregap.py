import unittest

from .check_anchor_comparison import ROOT, table
from .pregap import RATIOS, guarded
from .test_relock_trial import reading


class TestPreGap(unittest.TestCase):
    def test_bad_scale_cannot_move_reference(self):
        seq=[reading(0,0,d=200)]
        for i in range(1,8):
            seq.append(reading(i,2+i*.1,d=100 if i<5 else 160))
        steps=list(guarded(seq,'natural',1.25))
        self.assertEqual([s[-2] for s in steps],
            ['accepted','pending','pending','scale_rejected','scale_rejected','pending','pending','restarted'])
        self.assertEqual(steps[-1][4],1.25)
        self.assertAlmostEqual(steps[-1][3],2.7)
        self.assertEqual(list(guarded(seq[:-3],'natural',1.25)),steps[:-3])

    def test_symmetric_and_boundary(self):
        for d,accepted in [(80,1),(125,1),(79,0),(126,0)]:
            rows=[reading(0,0)]+[reading(i,2+i*.1,d=d) for i in range(1,4)]
            self.assertEqual(list(guarded(rows,'natural',1.25))[-1][-1],accepted)
        for limit in (.5,float('nan')):
            with self.assertRaises(ValueError):
                list(guarded([], 'natural',limit))

    def test_reconcile(self):
        data=table(ROOT/'pregap.csv',('clip','scene','method'))
        previous=table(ROOT/'relock_trial.csv',('scene','method','visibility'))
        self.assertEqual(len(data),20)
        for clip,n in (('arrival',259),('departure',240)):
            for scene in ('natural','masked'):
                for m in RATIOS:
                    r=data[clip,scene,m]
                    ref=data[clip,scene,'restart']
                    self.assertEqual(r['scheduled'],n)
                    self.assertEqual(r['masked'],15 if scene=='masked' else 0)
                    self.assertEqual(r['restarts'],sum(r['start_'+k] for k in ('both','wrong','unknown','uncertain')))
                    self.assertEqual(r['start_unknown']+r['start_uncertain'],0)
                    self.assertLessEqual(r['issued_wrong'],r['wrong'])
                    self.assertLessEqual(r['issued_both'],r['both'])
                    self.assertLessEqual(r['extra_unreviewed'],r['extra'])
                    self.assertEqual(r['emitted']-r['extra'],ref['emitted']-ref['extra'])
                    self.assertEqual(r['emitted']+r['rejected']+r['pending'],ref['emitted']+ref['pending'])
                    if scene=='natural':
                        self.assertEqual(r['extra_unreviewed'],0)
                    if clip=='arrival':
                        self.assertEqual(ref['emitted'],previous[scene,'restart','all']['emitted'])
                        self.assertEqual(r['emitted']-r['extra'],previous[scene,'timeout','all']['emitted'])
                        self.assertEqual((r['both'],r['wrong']),(10,5))
                    else:
                        self.assertEqual((r['both'],r['wrong']),(1,6))
