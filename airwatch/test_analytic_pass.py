from dataclasses import replace
import unittest

import numpy as np

from .analytic_pass import Pass


# Hand-constructed fixtures only. No held-out paths or noise streams.
EXAMPLE = Pass(0.,1500.,150.,90.,48.,-.35,1.4,.13,3.,23.,67.)


class AnalyticPassTests(unittest.TestCase):
    def test_frame_and_initial_state(self):
        x,v,a = EXAMPLE.state(0.)
        np.testing.assert_allclose(x,[0.,1500.,150.],atol=1.e-10)
        np.testing.assert_allclose(v,[48.,0.,1.4],atol=1.e-10)
        np.testing.assert_allclose(a,[-.35,-3.*np.sin(np.radians(67.)),.13],atol=1.e-10)
        self.assertEqual(EXAMPLE.station()['aspect_deg'],90.)
        self.assertEqual(replace(EXAMPLE,heading_deg=180.).station()['aspect_deg'],0.)
        self.assertEqual(replace(EXAMPLE,heading_deg=0.).station()['aspect_deg'],180.)

    def test_differentiation_and_clearance(self):
        h = 1.e-4
        t = np.linspace(-16.99,9.99,300)
        for path in (EXAMPLE,replace(EXAMPLE,bearing_deg=77.,heading_deg=41.,phase_deg=-36.)):
            pos,v,a = path.state(t)
            after,b,_ = path.state(t+h)
            before,c,_ = path.state(t-h)
            np.testing.assert_allclose((after-before)/(2*h),v,atol=1.e-7)
            np.testing.assert_allclose((b-c)/(2*h),a,atol=1.e-8)
            ground,alt = path.clearance()
            self.assertLessEqual(ground,np.min(np.linalg.norm(pos[:,:2],axis=1)))
            self.assertLessEqual(alt,np.min(pos[:,2]))

    def test_bad_geometry_and_unsupported_times(self):
        with self.assertRaises(ValueError):
            replace(EXAMPLE,period_s=0.)
        with self.assertRaises(ValueError):
            replace(EXAMPLE,lateral_mps2=float('nan'))
        with self.assertRaises(ValueError):
            EXAMPLE.state([1.,10.01])
        with self.assertRaises(ValueError):
            replace(EXAMPLE,longitudinal_mps2=4.).clearance()
