import unittest

import numpy as np

from .scale_challenge import changes,errors,CASES,SLOTS


class DepartureFromCenter(unittest.TestCase):
    def test_frozen_inputs_and_known_errors(self):
        center=np.array([639.5,359.5])
        changes_a=list(changes(center,347))
        changes_b=list(changes(center,347))
        self.assertEqual([s for s,z,m in changes_a],list(SLOTS))
        for (_,z,a),(_,v,b) in zip(changes_a,changes_b,strict=True):
            self.assertEqual(z,v)
            self.assertEqual(tuple(a),CASES)
            for k in CASES:
                np.testing.assert_array_equal(a[k],b[k])
            self.assertEqual(errors(a['matched'],a['matched'],(1280,720)),(0.,0.))
            for mode,want in [('pivot',abs(1-z)*np.hypot(12,6)),
                              ('offset',np.sqrt(5.)),('large',3*np.sqrt(5.))]:
                np.testing.assert_allclose(errors(a['matched'],a[mode],(1280,720)),want,atol=1.e-9)
            self.assertGreater(errors(a['matched'],a['roll'],(1280,720))[0],3.)
