import unittest
from collections import Counter
from .clip_choice import Review,choose,evaluate,transitions


class ClipChoiceTests(unittest.TestCase):
    def test_scoring(self):
        a=[Review(0,1,'ontime','correct',.5),Review(0,2,'ontime','wrong',.45),
           Review(0,3,'late','correct',.8),Review(0,4,'skipped','withheld',None),
           Review(0,5,'ontime','uncertain',.6),Review(0,6,'ontime','withheld',None)]
        grid={('fifo','winner'):a}
        arms={key[2]:events for key,_,events in evaluate(grid,list(grid))}
        self.assertEqual(arms[.5],('correct','screened','late','skipped',
                                   'uncertain_issued','unconfirmed'))
        self.assertEqual(transitions(arms[0],arms[.5])['avoided_wrong'],1)
        with self.assertRaises(ValueError):
            transitions(arms[0],arms[0][:-1])
        grid['other','winner']=a[::-1]
        with self.assertRaises(ValueError):
            list(evaluate(grid,list(grid)))

    def test_cost_trade(self):
        a={'raw':Counter(correct=5,wrong=2),'gated':Counter(correct=4,wrong=1),
           'alias':Counter(correct=4,wrong=1),'off':Counter()}
        self.assertEqual(choose(a,0),'raw')
        self.assertEqual(choose(a,1),'gated')
        self.assertEqual(choose(a,3),'gated')
        self.assertEqual(choose(a,6),'off')
        with self.assertRaises(ValueError):
            choose(a,-1)

    def test_invalid_review(self):
        for r in [Review(0,0,'skipped','correct',.6),Review(0,0,'late','wrong',None),
                  Review(0,0,'ontime','wrong',float('nan'))]:
            with self.assertRaises(ValueError):
                r.classify(.5)


if __name__=='__main__':
    unittest.main()
