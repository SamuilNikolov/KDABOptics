import unittest

from .rear_sequence import Pair, follow, consistent
from .rear_sequence_study import relative


def sample(span=25., x=0., score=.6, mode='full'):
    return Pair(mode,score,(x,10.,x+span,10.))


class SequenceTests(unittest.TestCase):
    def test_reacquisition_and_gap(self):
        p=sample()
        calls=[(0.,[p]),(1.,[]),(2.,[p]),(4.2,[p]),(5.,[p])]
        out=list(follow(calls,'motion'))
        self.assertEqual([r[1] for r in out],
                         ['unconfirmed','no_pair','accepted','unconfirmed','accepted'])
        self.assertEqual(out[2][2],(0.,p))
        self.assertEqual(out[4][2],(4.2,p))
        for i in range(1,len(calls)):
            self.assertEqual(list(follow(calls[:i],'motion')),out[:i])

    def test_no_same_frame_support(self):
        a=sample()
        b=sample(mode='alternate')
        self.assertEqual(list(follow([(1.,[a,b])],'pool'))[0][1],'unconfirmed')
        rows=[(1.,[a,b]),(2.,[sample(x=100.),b])]
        self.assertEqual(list(follow(rows,'pool'))[-1][0],b)
        self.assertIsNone(list(follow(rows,'motion'))[-1][0])

    def test_weak_is_never_a_witness(self):
        x=list(follow([(0.,[sample(score=.49)]),(1.,[sample()])],'motion50'))
        self.assertEqual([p[1] for p in x],['weak','unconfirmed'])

    def test_motion(self):
        a,b=sample(),sample(x=100.)
        self.assertTrue(consistent(a,b,1.,'scale'))
        self.assertFalse(consistent(a,b,1.,'motion'))
        self.assertFalse(consistent(a,sample(span=55.),1.,'scale'))
        self.assertAlmostEqual(relative(sample(x=2.5),a.xy),.1)

    def test_malformed(self):
        with self.assertRaises(ValueError):
            list(follow([(1.,[]),(1.,[])],'motion'))
        with self.assertRaises(ValueError):
            list(follow([(1.,[sample(),sample()])],'pool'))
        with self.assertRaises(ValueError):
            sample(span=-1)
