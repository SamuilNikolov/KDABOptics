import unittest
from types import SimpleNamespace

import numpy as np

from .optical_age_span import compare_epoch


class OpticalSpan(unittest.TestCase):
    def measure(self,d=42.,v=70.,**kwargs):
        return compare_epoch(10.,[d,0.,10.],[v,0.,0.],[0.,0.,10.],[1.,0.,0.],**kwargs)

    def test_hidden_age(self):
        sample=self.measure()
        self.assertEqual((sample.gap,sample.lower,sample.upper),(42.,-14.,42.))
        self.assertTrue(sample.overlaps(0.))
        self.assertFalse(self.measure(min_age=0.,max_age=.1).overlaps())
        self.assertFalse(self.measure(120.).overlaps())

    def test_reverse_and_band(self):
        sample=self.measure(-76.,-70.)
        self.assertEqual((sample.lower,sample.upper),(-76.,-20.))
        self.assertTrue(sample.overlaps())
        self.assertFalse(sample.overlaps(19.))

    def test_visual_clock(self):
        sample=self.measure()
        lens=SimpleNamespace(project=lambda p:(p[:,:2],np.ones(2,bool)))
        self.assertIsNone(sample.project(lens,9.999))
        self.assertIsNone(sample.project(lens,11.))
        np.testing.assert_allclose(sample.project(lens,10.5),[[35.,0.],[91.,0.]])
        self.assertEqual(sample.gap,42.)
        lens.project=lambda p:(p[:,:2],np.array([True,False]))
        self.assertIsNone(sample.project(lens,10.))

    def test_invalid(self):
        for bad in [dict(min_age=-.1),dict(max_age=np.nan),dict(min_age=1.)]:
            with self.assertRaises(ValueError):
                self.measure(**bad)
        with self.assertRaises(ValueError):
            self.measure(v=np.inf)
        with self.assertRaises(ValueError):
            compare_epoch(1.,[0.]*3,[0.]*3,[0.]*3,[0.]*3)
        with self.assertRaises(ValueError):
            self.measure().overlaps(-1.)
        with self.assertRaises(ValueError):
            self.measure().project(None,np.nan)
