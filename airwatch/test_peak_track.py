import unittest
from math import nan

import cv2
import numpy as np

from .parallel_axial import search
from .peak_track import MODES, follow
from .rear_match import Proposal, template
from .rear_peaks import candidates, distinct, distance


def pair(x,score=.6,d=30.):
    return Proposal(x-d*.5,20.,x+d*.5,20.,score,d)


class PeakTests(unittest.TestCase):
    def test_archived_search_equivalence(self):
        gray=np.full((120,200),128,np.uint8)
        for x in (50,74,130,154):
            cv2.circle(gray,(x,60),2,20 if x<100 else 80,-1)
        ref=template(gray,(50,60,74,60))
        control=search(gray,ref,None)
        peaks=candidates(gray,ref)
        self.assertGreater(len(peaks),1)
        self.assertEqual(peaks[0].coords(),control.coords())
        self.assertAlmostEqual(peaks[0].score,control.score,delta=1.e-5)
        self.assertFalse(candidates(np.full_like(gray,128),ref))

    def test_spatial_alternatives(self):
        a,b,c,e=pair(20),pair(21,.59),pair(28,.58),pair(20,.55,45.)
        self.assertEqual(distinct([c,b,e,a]),[a,c,e])
        self.assertEqual(distance(a,a),(0.,0.))
        self.assertAlmostEqual(distance(a,c)[0],8./30.)

    def test_confirm_uses_only_distinct_earlier_times(self):
        data=[(0.,[pair(20),pair(50)]),(.06,[pair(20)]),(.1,[pair(20)]),
              (.16,[]),(.2,[pair(20)]),(.6,[pair(20)])]
        results=list(follow(data,'confirm'))
        self.assertEqual([r[1] for r in results],['unconfirmed','unconfirmed','accepted',
                                                 'no_candidate','unconfirmed','unconfirmed'])
        self.assertEqual(results[2][0].frames,3)
        self.assertEqual(results[-1][2][0].frames,1)
        for mode in MODES:
            self.assertEqual(list(follow(data[:3],mode)),list(follow(data,mode))[:3])

    def test_recovery_and_reset(self):
        stream=[(0.,[pair(20)]),(.04,[pair(150,.61),pair(21)]),(.08,[pair(22)]),
                (.35,[pair(70)])]
        results=list(follow(stream,'twelve'))
        self.assertEqual(results[1][0].rank,2)
        self.assertEqual(results[2][0].parent,2)
        self.assertIsNone(results[3][0].parent)
        self.assertEqual(list(follow(stream,'winner'))[1][0].rank,1)

    def test_bad_input(self):
        for stream in ([(0.,[pair(nan)])],[(.3,[]),(.3,[])],[(0.,[pair(3.,d=0.)])]):
            with self.assertRaises(ValueError):
                list(follow(stream,'four'))


if __name__=='__main__':
    unittest.main()
