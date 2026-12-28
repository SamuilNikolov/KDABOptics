import unittest

from .view_votes import aspect,release,rules,separation
from .check_view_votes import check


class TestEyeVotes(unittest.TestCase):
    def test_reconciled(self):
        self.assertEqual(check(),576)

    def stream(self,rows,rule):
        items=((i,1.5+i*.1,ok,(a,b),(left,right))
               for i,(ok,a,b,left,right) in enumerate(rows))
        return [row[2] for row in rules(items) if row[1]==rule]

    def test_simultaneous_and_recent(self):
        rows=[(True,'a',None,0.,9.),(True,None,'a',0.,9.),(True,'a','a',0.,9.)]
        self.assertEqual(self.stream(rows,'both'),[None,None,'a'])
        self.assertEqual(self.stream(rows,'other_view'),[None,'a','a'])
        self.assertEqual(self.stream(rows,'separated5'),[None,'a','a'])
        self.assertEqual(self.stream(rows,'separated10'),[None,None,None])
        self.assertEqual(self.stream(rows,'repeat'),[None,'a','a'])

    def test_abstention_and_conflict(self):
        rows=[(True,'a','b',10.,20.),(True,'a','a',10.,20.),(False,None,None,None,None),
              (True,None,'a',10.,20.)]
        self.assertEqual(self.stream(rows,'either'),[None,'a',None,'a'])
        self.assertEqual(self.stream(rows,'other_view'),[None]*4)
        self.assertEqual(self.stream(rows,'a'),['a','a',None,None])
        self.assertEqual(self.stream(rows,'b'),['b','a',None,'a'])

    def test_window_end_and_course(self):
        rows=[(True,'a',None,179.,0.)]+[(True,None,None,None,None)]*6+[(True,None,'a',0.,-179.)]*2
        self.assertEqual(self.stream(rows,'other_view')[-2:],['a',None])
        self.assertEqual(self.stream(rows,'separated5')[-2:],[None,None])
        self.assertAlmostEqual(separation(-179.,179.),2.)
        self.assertIsNone(aspect([[0.,0.],[0.,1.]],[1.,2.]))
        self.assertAlmostEqual(aspect([[0.,0.],[12.,0.]],[0.,2.]),90.)

    def test_same_camera_change_and_no_backfill(self):
        rows=[(True,'a',None,0.,4.),(True,'a',None,2.,4.),(True,'a',None,3.,4.)]
        self.assertEqual(self.stream(rows,'changed'),[None,None,'a'])
        self.assertEqual(self.stream(rows,'other_view'),[None]*3)
        with self.assertRaises(ValueError):
            release([],0,('a','a'),(0.,0.),'unknown')
