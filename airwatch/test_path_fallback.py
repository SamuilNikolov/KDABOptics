import unittest

import numpy as np

from .path_fallback import MODES, combine, vote


class FallbackTests(unittest.TestCase):
    def test_coverage_and_disagreement(self):
        p = np.array([[[1, 4], [np.nan, np.nan], [17, 18], [np.nan, np.nan]]])
        h = np.array([[[np.nan, np.nan], [3, 5], [21, 24], [np.nan, np.nan]]])
        for mode, pair in (('fallback', [17,18]), ('average', [19,21]), ('envelope', [17,24])):
            np.testing.assert_allclose(combine(p,h,mode), [[[1,4],[3,5],pair,[np.nan,np.nan]]])
        for mode in MODES:
            np.testing.assert_allclose(combine(p,p,mode), p)

    def test_no_double_count_no_held_vote(self):
        x = np.full((1,8,2), np.nan)
        x[:, [2,4,5,7]] = [20.,22.]
        y = x.copy()
        y[:, 7] = [0., 4.]
        delta = np.zeros(8)
        self.assertEqual(vote(combine(x,y,'envelope'),delta).tolist(), [[3,1,3,2]])
        delta[7] = -42.
        self.assertEqual(vote(combine(x,y,'envelope'),delta).tolist(), [[3,1,3,-1]])

    def test_inputs(self):
        x = np.zeros((3,6,2))
        with self.assertRaises(ValueError):
            combine(x,x,'invalid')
        with self.assertRaises(ValueError):
            vote(x,np.zeros(5))
        for bad in ([2.,1.], [np.nan,1.], [0.,np.inf]):
            y = x.copy()
            y[0,3] = bad
            with self.assertRaises(ValueError):
                combine(x,y,'fallback')
