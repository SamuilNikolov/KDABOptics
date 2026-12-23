import unittest

from .persistent_support import Direction, POLICIES


def result(x=15.,y=0.,extra=False,peak=0):
    votes = dict(nominal=1,peak=peak,fast=peak,screened=int(extra),strict=0,moderate=int(extra))
    return dict(score=abs(x),votes=votes,geometry=dict(
        velocity_mps=[0.,1.],center_m=[x,y],bound_s=.25))


class PersistentTests(unittest.TestCase):
    def test_unbroken_direction(self):
        d = Direction()
        for i in range(21):
            r = d.update(result(extra=i>=6))
            self.assertEqual(r['nominal11'],i>=10)
            self.assertEqual(r['nominal21'],i>=20)
            self.assertEqual(r['moderate11'],i>=12)
            self.assertEqual(r['moderate21'],i>=20)
            self.assertEqual(r['screened11'],i>=10)
            self.assertFalse(r['strict11'])
        self.assertFalse(any(d.update(result(x=-15.)).values()))
        self.assertFalse(any(d.update(None).values()))
        self.assertFalse(any(d.update(result()).values()))

    def test_peak_prioritized_and_no_stale_votes(self):
        d = Direction()
        self.assertEqual(d.update(result(peak=2)),dict.fromkeys(POLICIES,True))
        for i in range(15):
            r = d.update(result(extra=True))
        self.assertTrue(r['screened11'])
        self.assertFalse(d.update(result())['screened11'])
        self.assertFalse(any(d.update(result(x=4.)).values()))
        self.assertFalse(any(d.update(result(extra=True)).values()))
