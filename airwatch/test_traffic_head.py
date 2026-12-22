import unittest
import numpy as np

from .traffic_head import replacement


class ReplacementTests(unittest.TestCase):
    def test_preserves_class_order_and_count(self):
        primary = np.repeat(np.arange(5),24)
        extra = np.repeat(np.arange(3),10)
        dst,src = replacement(primary,extra,.25,811)
        self.assertEqual(len(dst),18)
        self.assertEqual(len(set(dst)),18)
        self.assertEqual(len(set(src)),18)
        np.testing.assert_array_equal(primary[dst],extra[src])
        np.testing.assert_array_equal(np.bincount(primary[dst]),[6,6,6])
        np.testing.assert_array_equal((dst,src),replacement(primary,extra,.25,811))

    def test_reject_unbalanced_or_excessive_requests(self):
        primary = np.repeat(np.arange(5),24)
        extra = np.repeat(np.arange(3),10)
        for rate in [0,.5,.6]:
            with self.assertRaises(ValueError):
                replacement(primary,extra,rate,811)
        with self.assertRaises(ValueError):
            replacement(primary,extra[extra!=1],.25,811)
