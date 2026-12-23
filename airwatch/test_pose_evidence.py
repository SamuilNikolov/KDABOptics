import unittest

from .pose_evidence import PoseHistory,center,residuals


class PoseEvidenceTests(unittest.TestCase):
    def test_sign_wrap_and_independent_scale(self):
        o = dict(attitude=dict(heading_deg=358.,roll_deg=3.),
                 metric=dict(method='frontal_span',ellipsoid_m=-14.,range_m=700.))
        row = dict(heading_deg=1.,pitch_deg=4.,h=-9.)
        self.assertEqual(residuals(row,o,720.),dict(heading_deg=3.,height_m=5.,range_m=20.))
        o['metric']['method'] = 'constrained'
        self.assertEqual(residuals(row,o,720.),dict(heading_deg=3.))
        with self.assertRaises(ValueError):
            residuals(dict(row,h=None,heading_deg=float('inf')),o,None)

    def test_angles_and_baseline(self):
        self.assertIsNone(center([0.,180.,-5.],True))
        self.assertEqual(center([179.,-179.,179.],True),179.)
        h = PoseHistory()
        for i in range(15):
            out = h.step(i/5,1,dict(height_m=8. if i<10 else 18.,
                                    heading_deg=179. if i<10 else -175.))
            if i<14:
                self.assertNotIn(('height_m','change'),out)
        self.assertEqual(out['height_m','level'],dict(first=10,last=14,value=18.))
        self.assertEqual(out['height_m','change'],dict(first=0,last=14,value=10.))
        self.assertEqual(out['heading_deg','change']['value'],6.)

    def test_field_drop_and_interruption(self):
        h = PoseHistory()
        for i in range(16):
            out = h.step(i/5,1,dict(height_m=3.) if i==13 else dict(height_m=3.,roll_deg=1.))
        self.assertIn(('height_m','change'),out)
        self.assertNotIn(('roll_deg','level'),out)
        self.assertFalse(h.step(3.2,2,dict(height_m=3.)))
        for i in range(17,22):
            out = h.step(i/5,2,dict(height_m=3.))
        self.assertIn(('height_m','level'),out)
        self.assertFalse(h.step(5.,2,dict(height_m=3.)))
        with self.assertRaises(ValueError):
            h.step(5.2,None,dict(height_m=2.))
        self.assertFalse(h.step(5.2,None,{}))
