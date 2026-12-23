import unittest

from .decision_pairs import decide,match,outcome,pooled,PAIRS,POLICIES,SCOPES


class PairTests(unittest.TestCase):
    def test_conflicting_votes(self):
        self.assertEqual(decide('DA62','DA42'),
                         dict(base='DA62',agree=None,veto=None,fill='DA62',union=None))
        self.assertEqual(set(decide('DA42','DA42').values()),{'DA42'})
        self.assertEqual(set(decide(None,None).values()),{None})

    def test_abstention_handling(self):
        self.assertEqual(decide('B739',None),
                         dict(base='B739',agree=None,veto='B739',fill='B739',union='B739'))
        self.assertEqual(decide(None,'C172P'),
                         dict(base=None,agree=None,veto=None,fill='C172P',union='C172P'))
        self.assertEqual(outcome(False,None,'B739'),'missed')
        self.assertEqual(outcome(True,None,'B739'),'abstained')
        with self.assertRaises(ValueError):
            outcome(False,'DA62','DA62')
        with self.assertRaises(ValueError):
            decide(None,'other')

    def test_localization_must_match(self):
        r = dict(clip='c',frame='0',found='True',angle='0.01',anchor_px='1.25',
                 other_tracks='0',prediction='DA62')
        with self.assertRaises(ValueError):
            match([r,r,dict(r,other_tracks='1')])
        with self.assertRaises(ValueError):
            match([r,r,dict(r,angle='0.02')])
        self.assertIsNone(match([r,r,dict(r,prediction='DA42')])['Broad','Detect']['veto'])

    def test_complete_matrix(self):
        rows = [dict(seed=1,scope=s,first=a,second=b,policy=p,n=3,missed=1,abstained=int(p=='agree'),
                     correct=1,wrong=int(p!='agree')) for a,b in PAIRS for p in POLICIES for s in SCOPES]
        totals = list(pooled(rows,[1]))
        self.assertEqual(next(r for r in totals if r['policy']=='agree')['wrong_delta'],-1)
        with self.assertRaises(ValueError):
            list(pooled(rows[:-1],[1]))
        with self.assertRaises(ValueError):
            list(pooled(rows+rows[:1],[1]))
        with self.assertRaises(ValueError):
            list(pooled([dict(rows[0],missed=2,correct=0),*rows[1:]],[1]))
