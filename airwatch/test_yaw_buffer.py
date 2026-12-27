import unittest

import numpy as np

from . import yaw_buffer_trials as s
from .test_optical_guard import scene


class BufferTests(unittest.TestCase):
    def test_strict_requires_diversity_and_recent_support(self):
        t = np.arange(15)/10.
        v = np.arange(8,dtype=float)
        a = np.tile(v+.1,(len(t),1))
        a[:5,3:] = np.nan
        a[10:] = np.nan
        q = s.strict(t,v,a)
        self.assertTrue(np.isnan(q[:5]).all())
        np.testing.assert_allclose(q[5:11],.1)
        self.assertTrue(np.isnan(q[11:]).all())
        np.testing.assert_equal(q[:9],s.strict(t[:9],v,a[:9]))

    def test_exposure_stays_fixed_and_arrival_is_delayed(self):
        original = scene()
        original[5][3] = (.9,original[2][3])
        r = np.full(len(original[2]),.2)
        view = s.corrected(original,r,'wait300')
        for (a,f),(b,g) in zip(original[5],view[5],strict=True):
            self.assertEqual(b,max(a,f['t']+.3))
            self.assertEqual(f['t'],g['t'])
        self.assertEqual(view[5][3][0],.9)
        self.assertEqual(original[5][0][0],.1)
        with self.assertRaises(ValueError):
            s.corrected(original,r,'unknown')

    def test_refs_available_only_after_delivery(self):
        t = np.arange(480)/30.
        before = s.profiles(t,6.,'trial',835008,1)
        late = s.profiles(t,7.,'trial',835008,1)
        self.assertEqual(tuple(before),s.CASES)
        for k in ('consensus','strict','retain','wait150','wait300'):
            early = t+s.DELAYS.get(k,0.)<6.
            np.testing.assert_equal(before[k][early],late[k][early])
            self.assertTrue(np.isfinite(before[k]).all())

    def test_true_empty_reference_estimates(self):
        v = np.zeros(5)
        a = np.full((5,5),np.nan)
        self.assertTrue(np.isnan(s.strict(np.arange(5.),v,a)).all())
        a[0,0] = np.inf
        with self.assertRaises(ValueError):
            s.strict(np.arange(5.),v,a)
