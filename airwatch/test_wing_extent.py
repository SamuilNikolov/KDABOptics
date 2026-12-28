import unittest

import cv2
import numpy as np

from .pixel_audit import ACTORS
from .pixel_capture import SHOTS, stations
from .wing_extent import metric_crop, width
from .wing_trials import decide, vote


class TwinTests(unittest.TestCase):
    def test_config(self):
        self.assertEqual(set(SHOTS),set(ACTORS))
        self.assertEqual(SHOTS['twin42'][1],SHOTS['twin62'][1])
        self.assertEqual(ACTORS['jet739'],'B739')
        np.testing.assert_allclose(stations('jet739')[1]-stations()[1],[0.,0.,60.])

    def test_projection(self):
        im=np.full((240,640,3),75,np.uint8)
        for s in (-1,1):
            cv2.line(im,(320,120),(320+s*84,114),(220,220,220),2)
        patch=metric_crop(im,(320,120),12.,12.)
        self.assertAlmostEqual(width(patch),14.,delta=.45)
        self.assertAlmostEqual(width(patch),width(255.-patch),delta=.01)
        self.assertTrue(np.isnan(width(None)))
        self.assertTrue(np.isnan(width(np.zeros_like(patch))))
        self.assertIsNone(metric_crop(im,(0,0),12.,12.))

    def test_visual_consensus(self):
        self.assertEqual(vote(None,'DA42'),'DA42')
        self.assertIsNone(vote('DA42','DA62'))
        self.assertIsNone(vote(None,None))

    def setUp(self):
        self.data=np.full((60,2,2),13.8)
        self.labels={s:(1,'DA42',None) for s in range(60)}

    def test_family(self):
        answers=decide(self.data,self.labels,'edge')
        self.assertIsNone(answers[10])
        self.assertEqual(answers[11],'DA62')
        self.assertEqual(decide(self.data,self.labels,'uncorrected')[11],'DA42')
        self.labels[12]=(1,None,'B739')
        answers=decide(self.data,self.labels,'edge')
        self.assertIsNone(answers[12])
        self.assertIsNone(answers[35])
        self.assertEqual(answers[36],'DA62')

    def test_no_bridge(self):
        self.labels[20]=(2,None,'DA42')
        self.data[40:,:,1]=np.nan
        answers=decide(self.data,self.labels,'edge')
        self.assertIsNone(answers[21])
        self.assertEqual(answers[32],'DA62')
        self.assertIsNone(answers[41])
        self.assertEqual(answers[39],'DA62')
        self.assertEqual({s:a for s,a in answers.items() if s<=39},
                         decide(self.data[:40],{s:self.labels[s] for s in range(40)},'edge'))

    def test_disagreement(self):
        self.data[:,1,1]+=1.
        self.assertIsNone(decide(self.data,self.labels,'edge')[25])
        self.data[:,:,1]=12.75
        self.assertEqual(decide(self.data,self.labels,'edge')[25],'DA42')
        self.assertIsNone(decide(self.data,{k:(1,None,None) for k in self.labels},'edge')[25])
        self.data[:,:,0]=32.
        self.assertIsNone(decide(self.data,self.labels,'edge')[25])
