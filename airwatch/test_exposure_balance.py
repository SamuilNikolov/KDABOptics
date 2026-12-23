import unittest

from .exposure_balance import audit,decompose


class ExposureBalanceTests(unittest.TestCase):
    def test_cancellation(self):
        # Reference moves two metres down and an arbitrary amount in depth.
        values = decompose([0,0,0],[1,0,0],[100,3,0],[250,1,0])
        self.assertEqual(values,(9.,4.,-12.,1.))

    def test_perpendicular_and_reinforcement(self):
        eye = [21,-2,17]
        v = decompose(eye,[0,1,0],[23,100,17],[23,120,20])
        for a,b in zip(v,(4.,9.,0.,13.)):
            self.assertAlmostEqual(a,b)
        self.assertEqual(decompose(eye,[0,1,0],[23,100,17],[24,120,17]),(4.,1.,4.,9.))

    def test_archive(self):
        self.assertEqual(audit(),22626)
