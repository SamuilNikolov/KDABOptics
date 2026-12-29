import unittest

from .relock_trial import compatible, releases, score
from .relock_review import review
from .check_relock import check


def reading(i,t,x=100.,d=100.):
    return (i,t,x,0.,x+d,0.,.9,20,'observed',d)


def issued(rows,scene='natural'):
    return {(i,m):s for i,m,s in releases(rows,scene)}


class TestRelock(unittest.TestCase):
    def test_pair_geometry(self):
        first=(1.,0.,0.,100.,0.,100.)
        self.assertTrue(compatible(first,(1.11,5.,0.,109.,0.,104.)))
        self.assertFalse(compatible(first,(1.18,5.,0.,109.,0.,104.)))
        self.assertFalse(compatible(first,(1.11,0.,0.,113.,0.,113.)))
        self.assertFalse(compatible(first,(1.11,27.,0.,127.,0.,100.)))

    def test_delayed_restart_and_no_backfill(self):
        rows=[reading(i,t) for i,t in enumerate([0.,1.,2.1,2.2,2.3,2.4])]
        result=issued(rows)
        self.assertEqual([result[i,'restart'] for i in range(6)],
            ['accepted','accepted','pending','pending','restarted','accepted'])
        self.assertEqual(result[5,'timeout'],'lost_lock')
        for k,v in issued(rows[:-2]).items():
            self.assertEqual(v,result[k])
        rows[3]=(3,2.2,None,None,None,None,None,None,'ambiguous',None)
        self.assertEqual(issued(rows)[5,'restart'],'pending')

    def test_mask(self):
        rows=[reading(i,t) for i,t in enumerate([14.9,15.,15.4,16.4,16.5,16.6,16.7])]
        result=issued(rows,'masked')
        self.assertEqual(result[3,'direct'],'masked')
        self.assertEqual(result[4,'timeout'],'lost_lock')
        self.assertEqual(result[4,'restart'],'pending')
        self.assertEqual(result[6,'restart'],'restarted')
        self.assertEqual(issued(rows)[4,'timeout'],'accepted')

    def test_reference_and_review(self):
        self.assertEqual(score((0,0,100,0,'clear'),(0,0,100,12)),.12)
        self.assertIsNone(score(None,()))
        groups={'start':{1},'additional':{1,2}}
        one={'frame':1,'verdict':'both'}
        two={'frame':2,'verdict':'uncertain'}
        for labels in ([one],[one,two,two],[one,dict(two,verdict='bad')]):
            with self.assertRaises(ValueError):
                list(review(groups,labels))
        self.assertEqual(list(review(groups,[one,two]))[1]['uncertain'],1)

    def test_tables(self):
        self.assertEqual(check(),23)
