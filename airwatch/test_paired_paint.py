import unittest
from unittest.mock import Mock

from .paired_paint import counts,decide,evaluate,VARIANTS,METHODS,Pair


def decision(a,b):
    return dict(**decide(a,b),stock=b)


class PairedPaintTests(unittest.TestCase):
    def test_missing_vs_withheld(self):
        yes = decision('DA42','DA42')
        no = decision(None,None)
        change = decision('DA62','DA42')
        original = [None,yes,no,yes]
        edited = [yes,change,yes,None]
        a = counts('DA42','base',original,edited)
        self.assertEqual(a,dict(n=4,found=3,decided=3,correct=2,paired=1,switches=1,
                               detection_changes=2,decision_changes=3))
        b = counts('DA42','agree',original,edited)
        self.assertEqual((b['paired'],b['switches'],b['decision_changes']),(0,0,4))
        with self.assertRaises(ValueError):
            counts('DA42','base',original,edited[1:])

    def test_checks_saved_control(self):
        data = {v:[decision('DA42',None)] for v in VARIANTS}
        samples = {('DA42','landing'):dict(data=data)}
        rows = evaluate(samples,{})
        self.assertEqual(len(rows),len(METHODS)*(len(VARIANTS)-1))
        controls = {'base':{('DA42','landing','red'):dict(n=0)}}
        with self.assertRaisesRegex(ValueError,'control mismatch'):
            evaluate(samples,controls)

    def test_calibration_and_clock(self):
        pair = Pair.__new__(Pair)
        pair.lens = Mock(h=720,w=1280)
        pair.last = 2
        with self.assertRaises(ValueError):
            pair.step(Mock(shape=(720,1280)),2)
        with self.assertRaises(ValueError):
            pair.step(Mock(shape=(720,1280,3)),3)
