"""Exercise prefix fits with synthetic bearings. No private observations are needed."""
import unittest
import numpy as np

from .projection_vector_first_study import first, prefix, score, verify_slots


class Cutoff(unittest.TestCase):
    def setUp(self):
        self.b = np.tile([[0., 1.], [-1., 0.]], (1, 6, 1))
        self.z = np.tile([7., -4.], (1, 6))
        self.present = np.ones_like(self.z, dtype=bool)

    def test_cutoff_independent_of_future(self):
        for j in (1, 2):
            k = 4*j
            b, z = self.b.copy(), self.z.copy()
            b[:, k:] = np.nan
            z[:, k:] = 1e6
            np.testing.assert_allclose(prefix(b, z, self.present, j), [[7., -4.]])
        with self.assertRaises(ValueError):
            prefix(self.b, self.z, self.present, 0)

    def test_rank_restored_and_missing_last_receipt(self):
        self.b[:, :4] = [0., 1.]
        direction = np.array([[25., 0.]])
        short = prefix(self.b, self.z, self.present, 1)
        self.assertEqual(score(short, direction)[0], 'U')
        self.present[:, 7] = False
        self.z[:, 7] = np.nan
        long = prefix(self.b, self.z, self.present, 2)
        self.assertEqual(score(long, direction)[0], 'C')
        self.assertEqual(score(long, -direction)[0], 'I')
        self.assertEqual(score(np.array([[0., 1.]]), direction)[0], 'I')

    def test_warnings_and_slots(self):
        data = np.zeros((4, 3, 2))
        data[1, 0] = 3, 4
        data[1, 1] = 5, 6
        data[2, 1] = 0, -5
        data[3, 2] = 3.1, 4
        np.testing.assert_array_equal(first(data), [0, 1, 2, 3])
        slots = np.arange(3, 15)[None, :]*30
        verify_slots(slots, self.present)
        for t in (59, 91):
            slots[0, 0] = t
            with self.assertRaises(ValueError):
                verify_slots(slots, self.present)
        self.present[0, 0] = False
        verify_slots(slots, self.present)
