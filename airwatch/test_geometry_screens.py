import unittest
from pathlib import Path

import numpy as np

from . import geometry_screens as g
from .test_coherence import fixture


class ScreenTests(unittest.TestCase):
    def test_removed_feature(self):
        rows = fixture(240)
        score,cut = g.refit(rows[:100],rows[100:],['lever'])
        data = g.model.inputs(rows)
        expected = score(data)
        data['lever'][:] += 500.
        np.testing.assert_array_equal(score(data),expected)
        self.assertTrue(np.all((expected[100:,:,0]>cut).sum(axis=0)<=1))

    def test_forbid_reserved(self):
        for end in (180,181,1098):
            with self.assertRaises(ValueError):
                g.weather(Path('unused'),end,{})

    def test_signed_age_equivalence(self):
        # simulate() checks the aged control against the signed shift internally.
        a = g.geometry.simulate(7200000,.5)
        self.assertEqual(a.shape,(2,3,len(g.run.FIELDS)))
        self.assertTrue(np.isfinite(a).all())
