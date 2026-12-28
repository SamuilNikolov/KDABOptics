import unittest

from .vote_persistence import replay,aggregate,decisions


class CarryTests(unittest.TestCase):
    def test_checked_tables(self):
        from .check_vote_persistence import check
        self.assertEqual(check(),22)

    def test_timing_and_reset(self):
        rows=[(0.,True,'a'),(.1,True,'a'),(.2,True,None),(.3,True,None),
              (.4,True,None),(.5,True,None),(.6,True,'b'),(.7,False,'b'),
              (.8,True,'b'),(1.,True,'b')]
        labels=list(replay(rows,'two300'))
        self.assertEqual([r[0] for r in labels],[None,'a','a','a','a',None,None,None,None,None])
        self.assertEqual(labels[5][2],'expired')
        self.assertEqual(labels[7][2],'unavailable')
        self.assertAlmostEqual(labels[4][1],.3)

    def test_switch(self):
        rows=[(i*.1,True,x) for i,x in enumerate(['a','a','b','b','other',None,'a'])]
        out=list(replay(rows,'two300'))
        self.assertEqual([r[0] for r in out],[None,'a',None,'b',None,None,None])
        with self.assertRaises(ValueError):
            list(replay([rows[0],rows[0]],'instant'))

    def test_reference_never_changes_release(self):
        inputs=[(0,1.,'supported','a',None),(1,1.1,'unsupported','a',None),
                (2,1.2,'supported',None,None),(3,1.3,'missing',None,None)]
        a=list(decisions([('testbed','guarded',1,'a',inputs)]))
        b=list(decisions([('testbed','guarded',1,'b',inputs)]))
        self.assertEqual([r[9:] for r in a],[r[9:] for r in b])
        raw=next(r for r in aggregate(a) if r['policy']=='two300')
        self.assertEqual((raw['correct'],raw['unaudited'],raw['withheld']),(1,1,2))

    def test_gains_and_losses(self):
        inputs=[(i,.1*i,'field',v,d) for i,(v,d) in enumerate([
            ('a',None),(None,'a'),('b','b'),(None,'b')])]
        data=list(aggregate(decisions([('field','family',1,'a',inputs)])))
        r=next(x for x in data if x['policy']=='archived')
        self.assertEqual((r['extra_correct'],r['lost_correct'],r['extra_wrong']),(1,1,1))
        self.assertEqual(r['longest_wrong_run'],2)
        self.assertIsNone(r['carried'])
