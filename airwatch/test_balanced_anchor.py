import unittest
from .balanced_anchor import WEIGHTS,values,weights
from .check_balanced_anchor import check


class TestBalance(unittest.TestCase):
    def test_different_units(self):
        a,b,c,d=('a',1,1),('a',1,2),('a',2,3),('b',1,4)
        counts={a:1,b:2,c:3,d:4}
        for k,expected in zip(WEIGHTS,[(.1,.2,.3,.4),(.25,)*4,(1/6,1/6,1/3,1/3),(.125,.125,.25,.5)],strict=True):
            self.assertEqual(tuple(weights(counts,k).values()),expected)
        with self.assertRaises(ValueError):
            weights({a:0},'draw')

    def test_duplicate_draw_changes_only_pooled_summary(self):
        a,b=('a',0,1),('b',0,2)
        for k in WEIGHTS:
            self.assertEqual(weights({a:5,b:5},k)==weights({a:10,b:5},k),k!='draw')

    def test_ends_and_signs(self):
        self.assertEqual(values(-6.,-5.),(5.5,-5.5,False,True,False,True,False,True,True))
        self.assertEqual(values(5.,6.)[3:5],(False,True))
        self.assertTrue(values(20.,21.)[2])
        with self.assertRaises(ValueError):
            values(2.,1.)

    def test_tables(self):
        self.assertEqual(check(),96)
