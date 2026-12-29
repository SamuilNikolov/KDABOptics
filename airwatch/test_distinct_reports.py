import unittest

import numpy as np

from .distinct_reports import confirm,summary
from .rolling_evidence import decode,encode


class ConfirmationTests(unittest.TestCase):
    def test_gap_and_conflict(self):
        x=decode([b'IIMAMAMMA',b'IIAIBBMMM',b'BMBIAMAMA'])
        y,count=confirm(x,2,3)
        self.assertEqual(encode(y).tolist(),[b'UIMUMAMMU',b'UIUUUBMMM',b'UMBUUMAMA'])
        self.assertEqual(count[0,5],2)
        self.assertEqual(count[0,-1],1)
        self.assertEqual(count[2,4],1)
        self.assertTrue((y[x==3]==3).all())

    def test_change_does_not_reset_run(self):
        x=decode([b'AAAMMMIIB',b'IIAMMAAAA'])
        y,_=confirm(x,2,4)
        clock=np.tile(np.arange(7)+.05,(2,1))
        info=summary(y,1,x,y,clock)
        self.assertEqual(info['correct'],2)
        self.assertEqual(info['without_two_current'],1)
        self.assertEqual(info['by_1'],1)
        self.assertEqual(info['any_wrong'],1)
        self.assertEqual(info['correct_without_error'],1)

    def test_prefix_and_invalid_inputs(self):
        rng=np.random.default_rng(463)
        a=rng.integers(-1,4,(88,9))
        for needed,span in ((2,2),(2,3),(2,4),(3,4)):
            ans,n=confirm(a,needed,span)
            for j in range(1,9):
                np.testing.assert_array_equal(ans[:,:j],confirm(a[:,:j],needed,span)[0])
            self.assertTrue((n[ans<=1]>=needed).all())
        with self.assertRaises(ValueError):
            confirm(a,3,2)
