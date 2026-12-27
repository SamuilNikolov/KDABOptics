import unittest
import numpy as np

from .pass_vote import Vote,winner
from .pass_trial import score,source
from .pass_checks import AIRPORTS,bounds


BOX = [20,10,100,40]
JET = np.array([.01,.02,.01,.06,.90])
TWIN = np.array([.01,.90,.01,.06,.02])


class TestPassVote(unittest.TestCase):
    def test_unsupported(self):
        row = dict(frame=3,box=BOX,source='airplane',pair=True,
                   labels=dict(vote=None,single='C172P'))
        a,b = list(score('cve',[row],{3:BOX},source('cve')[4]))
        self.assertEqual((a['scope'],a['agree'],a['unresolved']),('unsupported',0,1))
        self.assertEqual((b['disagree'],b['agree'],b['unresolved']),(1,0,0))

    def test_motion_break(self):
        for t,b in ((.7,BOX),(.4,[80,10,160,40]),(.4,None)):
            v = Vote()
            for i in range(4):
                out = v.step(i/10,BOX,JET)
                self.assertEqual(out,'B739' if i==3 else None)
            self.assertIsNone(v.step(t,b,JET if b else None))
            self.assertIsNone(v.step(t+.1,BOX,JET))

    def test_no_carry(self):
        v = Vote()
        for i in range(8):
            v.step(i/10,BOX,JET)
        self.assertIsNone(v.step(.8,BOX,None))
        for i in range(9,21):
            v.step(i/10,BOX,None)
        self.assertIsNone(v.step(2.1,BOX,JET))

    def test_divided(self):
        v = Vote()
        for i,p in enumerate((JET,JET,TWIN,TWIN)):
            self.assertIsNone(v.step(i/10,BOX,p))
        self.assertIsNone(winner(np.array([.1,.1,.1,.15,.55])))

    def test_time_and_validation(self):
        v = Vote()
        v.step(1,BOX,None)
        with self.assertRaises(ValueError):
            v.step(1,BOX,JET)
        with self.assertRaises(ValueError):
            v.step(2,BOX,np.zeros(5))

    def test_annotated_bounds(self):
        for name,(_,w,h,*_) in AIRPORTS.items():
            for i,(l,t,r,b) in bounds(name).items():
                self.assertTrue(i>=0 and i%3==0 and 0<=l<r<=w and 0<=t<b<=h)

    def test_mistarget_and_family(self):
        row = dict(frame=0,box=BOX,source='airplane',pair=False,
                   labels=dict(vote='B739',single=None,forced='DA42'))
        out = list(score('bre',[row],{0:BOX},'B739'))
        self.assertEqual(out[0]['scope'],'family')
        self.assertEqual((out[0]['agree'],out[1]['unresolved'],out[2]['disagree']),(1,1,1))
        out = list(score('b739',[row],{0:[300,10,380,40]},'B739'))
        self.assertEqual((out[0]['miss'],out[0]['other_typed'],out[0]['agree']),(1,1,0))
        with self.assertRaises(ValueError):
            list(score('b739',[row,row],{0:BOX},'B739'))
