import unittest

import numpy as np

from .cycle_results import rules
from .cycle_trials import CASES,FIRST,design,mask
from .return_results import layout
from . import cycle_trials as study


class CycleTests(unittest.TestCase):
    def test_boundaries(self):
        t = np.array([-.1,0.,1.49,1.5,3.,4.49,4.5,9.])
        self.assertEqual(mask(t,[1.5]*3).tolist(),
                         [False,True,True,False,True,True,False,False])
        self.assertEqual(mask(t,[1.5]*5).tolist(),
                         [False,True,True,False,True,True,False,False])
        self.assertTrue(mask(np.array([6.]),[1.5]*5)[0])
        with self.assertRaises(ValueError):
            design(FIRST,'none')

    def test_independent_partition(self):
        cases = [(k,m) for k,s,t,m in layout(True,study) if s==t=='all']
        self.assertEqual(tuple(k for k,_ in cases),CASES)
        self.assertTrue(all(m.sum()==1200 for _,m in cases))
        self.assertTrue(np.all(np.sum([m for _,m in cases],axis=0)==1))

    def test_camera_veto_and_fallback(self):
        cuts = dict(margin=1.9,camera=.5,contrast=.9)
        plain = np.array([25.,25.,25.,-25.,25.,25.])
        mixed = np.full(len(plain),23.)
        margin = np.array([-.1,0.,.4,2.,-np.inf,3.])
        image = np.array([.6,.8,.6,.6,.9,.5])
        bank = dict(camera=(image,mixed),union=(margin,plain),learned=(image,plain))
        result = rules(bank,cuts)
        self.assertEqual(result['guard'][0].tolist(),[False,False,True,False,False,False])
        self.assertEqual(result['rescue'][0].tolist(),[False,False,True,True,False,True])
        self.assertEqual(result['rescue'][1][2],23.)
        self.assertEqual(result['rescue'][1][3],-25.)
