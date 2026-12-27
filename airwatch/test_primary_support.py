import unittest
from .primary_support import Support,filtered


class SupportTests(unittest.TestCase):
    def test_persistence(self):
        a = [20,20,48,30]
        b = [24,22,53,32]
        sequence = [a,None,b,a,b]
        for name,expected in (('single',[1,0,1,1,1]),('previous',[0,0,0,1,1]),
                              ('either',[0,0,1,1,1]),('both',[0,0,0,0,1])):
            test = Support(name)
            self.assertEqual([test.accept(i*.1,x) for i,x in enumerate(sequence)],expected)

    def test_discontinuity(self):
        a = [1,1,14,9]
        check = Support('either')
        for i,box in enumerate([a,[50,1,62,10],[1,1,77,9],a]):
            self.assertFalse(check.accept(i*.1,box))
        self.assertFalse(check.accept(1.,a))
        self.assertTrue(check.accept(1.1,a))
        for t in [1.1,1.,float('nan')]:
            with self.assertRaises(ValueError):
                check.accept(t,a)
        with self.assertRaises(ValueError):
            check.accept(1.2,[0,0,0,1])

    def test_preserve_input_and_no_lookahead(self):
        row = dict(pts_s=0.,detections=[dict(box=[1,1,30,10])])
        more = [row,dict(row,pts_s=.1)]
        self.assertEqual(list(filtered([row],'either')),list(filtered(more,'either'))[:1])
        self.assertEqual(len(row['detections']),1)
        self.assertEqual(list(filtered(more,'either'))[1],more[1])
        with self.assertRaises(ValueError):
            list(filtered([dict(row,detections=row['detections']*2)],'single'))
