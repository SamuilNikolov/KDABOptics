import unittest
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from .peak_worker_report import backlog, check
from .peak_workers import search
from .rear_match import template


class WorkersTest(unittest.TestCase):
    def test_queue_and_idle(self):
        self.assertEqual(list(backlog([0.,40.,80.,200.],[60.,45.,20.,17.])),[60.,65.,45.,17.])
        for t,c in (([0.,0.],[2.,2.]),([1.],[-2.]),([1.,2.],[3.])):
            with self.assertRaises(ValueError):
                list(backlog(t,c))

    def test_uncertain_is_unscored(self):
        x=(20.,20.,60.,20.)
        self.assertEqual(check(None,x),'uncertain')
        self.assertEqual(check(x,None),'withheld')
        self.assertEqual(check(x,(24.,20.,60.,20.)),'correct')
        self.assertEqual(check(x,(25.,20.,60.,20.)),'wrong')

    def test_worker_order(self):
        img=np.random.default_rng(478).integers(0,30,(110,180),dtype=np.uint8)+128
        for x in (65,89):
            cv2.circle(img,(x,55),3,30,-1)
        ref=template(img,(65,55,89,55))
        control=search(img,ref,None)
        with ThreadPoolExecutor(max_workers=2) as pool:
            parallel=search(img,ref,pool)
        self.assertEqual(parallel[0].coords(),control[0].coords())
        self.assertAlmostEqual(parallel[0].score,control[0].score,delta=1.e-5)


if __name__=='__main__':
    unittest.main()
