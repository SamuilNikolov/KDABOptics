import unittest

import cv2
import numpy as np

from .exit_centers import MODES,refine,scale_errors


class ExitTests(unittest.TestCase):
    def test_disc_pair(self):
        frame=np.full((100,160),210,np.uint8)
        for center in [(40,50),(120,50)]:
            cv2.circle(frame,center,4,20,-1)
        target=(40.,50.,120.,50.)
        initial=(37.,51.,123.,49.)
        base=scale_errors(initial,target)
        for mode in MODES[1:]:
            adjusted,state=refine(frame,initial,mode)
            self.assertEqual(state,('refined','refined'))
            after=scale_errors(adjusted,target)
            self.assertLess(abs(after[2]),abs(base[2]))
            self.assertLess(after[-1],base[-1])

    def test_no_signal_and_edge(self):
        x=np.zeros((100,160),np.uint8)
        p=(0.,50.,80.,50.)
        for mode in MODES[1:]:
            self.assertEqual(refine(x,p,mode),(p,('edge','flat')))
        with self.assertRaises(ValueError):
            refine(x,(0.,0.,-1.,0.),'ring')

    def test_spacing_is_not_localization(self):
        e=scale_errors((20.,0.,70.,0.),(0.,0.,50.,0.))
        self.assertEqual(e,(50.,50.,0.,0.,40.,40.))
        e=scale_errors((0.,0.,25.,0.),(0.,0.,50.,0.))
        self.assertEqual(e[2:4],(-50.,100.))


if __name__=='__main__':
    unittest.main()
