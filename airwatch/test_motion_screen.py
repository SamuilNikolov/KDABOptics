import time
from pathlib import Path
import unittest

import numpy as np

from . import motion_pool as pool
from . import motion_screen as test


def sample(n):
    rows = np.zeros((n,3,4,9))
    for i in (1,2):
        sign = 1 if i==1 else -1
        rows[:,i,0] = [2,1,0,1,2,40,sign*24,4,3.]
        rows[:,i,1] = [0,1,0,1,3,40,sign*40,5,5.]
        rows[:,i,2] = [0,1,0,1,7,40,sign*60,6,6.]
    return rows


class GateTests(unittest.TestCase):
    def test_first_and_repeat(self):
        data = sample(1)
        first = test.evaluate(data,np.array([40]),'z28','first',.7)
        repeat = test.evaluate(data,np.array([40]),'z28','repeat',.7)
        self.assertTrue(first[0,1,0])
        self.assertFalse(first[0,1,1])
        self.assertTrue(repeat[0,1].all())
        self.assertTrue(repeat[0,2].all())
        self.assertTrue(test.evaluate(data,np.array([40]),'reference','first',.7)[0,1].all())
        # The candidate at 3 s wins even though the later one is stronger.
        old = test.decide(data[:,:,:2],'z28','repeat',.7)
        np.testing.assert_array_equal(old[2],test.decide(data,'z28','repeat',.7)[2])

    def test_control_and_early(self):
        data = sample(3)
        data[0,0,1] = data[0,1,1]
        data[1,1,1,2] = 1
        data[2,1,1,3] = 0
        scores = test.evaluate(data,np.full(3,40),'reference','first',.7)
        self.assertTrue(scores[:,1,1].all())
        self.assertFalse(scores[:,1,2].any())
        self.assertFalse(scores[0,2,2])
        self.assertTrue(scores[1:,2,2].all())

    def test_multiple_comparison_budget(self):
        data = sample(200)
        data[:4,1,2,6] = [180,140,130,129]
        cut,n = test.fit(data,'reference','repeat')
        self.assertEqual(n,2)
        self.assertEqual(cut,3.25)
        self.assertEqual(test.fit(data,'reference','first'),(1.,0))

    def test_reject_blind(self):
        with self.assertRaises(ValueError):
            pool.generate(Path('.'),Path('.'),1098,time.time()+1)
        with self.assertRaises(ValueError):
            list(test.report(sample(3)))
