import unittest
import numpy as np

from .restored_depth_study import fit


class RestoredFit(unittest.TestCase):
    def test_never_publish_a_recovered_state_before_switch(self):
        slots = np.arange(480)
        first = dict(raw=np.zeros((480, 3)))
        second = dict(raw=np.zeros((480, 3))+50)
        x, code = fit([(slots, first), (slots, second)], 'raw', 66, 195, set(slots)-{198})
        np.testing.assert_allclose(x[49, :3], 0.)
        np.testing.assert_allclose(x[50, :3], 50.)
        self.assertTrue(np.isnan(x[51]).all())
        self.assertEqual(code[51], 2)
        self.assertEqual(code[0], 1)

    def test_sparse_new_identity_never_borrows_old_positions(self):
        slots = np.arange(480)
        values = np.zeros((480, 3))
        x, code = fit([(slots, dict(raw=values)), (slots[185:], dict(raw=values[185:]))],
                      'raw', 66, 195, set(slots))
        self.assertTrue(np.isnan(x[50]).all())
        self.assertEqual(code[50], 3)
