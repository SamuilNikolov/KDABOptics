import unittest
from pathlib import Path

import numpy as np

from . import coherence_envelope as e
from .test_coherence import fixture


class SensitivityTests(unittest.TestCase):
    def test_age_equivalence(self):
        # A state half a second older at 60 m/s mimics a 30 m discrepancy.
        self.assertEqual(e.margin(-30.,60.,0.,.5,0.),0.)
        self.assertEqual(e.margin(30.,60.,0.,.5,0.),0.)
        self.assertAlmostEqual(e.margin(-45.,60.,2.,.5,1.96),11.08)
        for invalid in (-1.,float('nan')):
            with self.assertRaises(ValueError):
                e.margin(30.,60.,1.,invalid,1.)

    def test_counts(self):
        a = fixture(6)
        sizes = np.asarray(e.run.base.SIZES)
        out = e.trial(a,sizes)
        for scale in (0.,1.96):
            old = np.full(3,7)
            for age in e.AGES:
                den,counts = out[age,scale,0]
                self.assertEqual(den,6)
                np.testing.assert_array_equal(counts,sum(out[age,scale,s][1] for s in sizes))
                self.assertTrue(np.all(counts[:,0]<=old))
                old = counts[:,0]

    def test_excludes_confirmation(self):
        for end in (e.run.CAL_END,e.run.CAL_END+1,e.run.BLIND_START+e.report.BLOCK):
            with self.assertRaises(ValueError):
                e.sweep(Path('unused'),end)
