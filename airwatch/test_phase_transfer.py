import unittest

from .phase_transfer import vote,fit,apply,score,TRAIN,TEST


class TransferTests(unittest.TestCase):
    def test_penalty_and_ties(self):
        hist = dict(DA42=10,DA62=2)
        self.assertEqual(vote(hist,('DA42','DA62'),1),'DA42')
        self.assertIsNone(vote(hist,('DA42','DA62'),5))
        self.assertIsNone(vote(hist,(None,'DA62'),1))
        self.assertIsNone(vote({},('DA42','DA42'),1))

    def test_only_opposite_phase(self):
        pair = ('DA42','DA62')
        train = [(s,p,a,True,pair) for s in TRAIN
                 for p,a in [('departure','DA42'),('landing','DA62')]]
        policy = fit(train)
        self.assertEqual(apply(policy['departure'],pair)['cost100'],'DA62')
        self.assertEqual(apply(policy['landing'],pair)['cost100'],'DA42')
        self.assertIsNone(apply(policy['landing'],('DA42',None))['cost1'])
        with self.assertRaises(ValueError):
            fit(train+[(TEST,'landing','DA42',True,pair)])
        with self.assertRaises(ValueError):
            list(score(train,policy))

    def test_misses_survive(self):
        test = [(TEST,'landing','DA42',False,(None,None))]
        self.assertTrue(all(r['missed']==1 for r in score(test,{'landing':{}})))
