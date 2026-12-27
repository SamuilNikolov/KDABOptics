import unittest
import numpy as np

from .crop_sampling import area_patch,prepare,paired
from .images import extract


class SamplingTests(unittest.TestCase):
    def test_channel_control(self):
        rng = np.random.default_rng(719)
        planes = rng.integers(0,255,(2,144,256),dtype=np.uint8)
        variants = prepare(planes,128.,72.,144.)
        for key in ('original','area'):
            self.assertEqual(variants[key].shape,(3,2,56,96))
            self.assertTrue(np.any(variants[key][:,1]))
            self.assertTrue(np.all(variants[key+'_still'][:,1]==0))
            np.testing.assert_array_equal(variants[key][:,0],variants[key+'_still'][:,0])
        self.assertFalse(np.array_equal(variants['original'],variants['area']))
        args = (planes,96.,74.,45.)
        np.testing.assert_array_equal(area_patch(*args),extract(*args))
        with self.assertRaises(ValueError):
            area_patch(planes,96.,74.,-1.)

    def test_loss(self):
        def net(index):
            logits = np.zeros((3,15))
            logits[:,index] = 10.
            return logits
        samples = [('sky','C172P',dict(original=1,area=2)),
                   ('sky','C172P',dict(original=0,area=1))]
        result = paired(samples,{'test':net})
        for row in result:
            self.assertEqual(row['correct'],1)
            self.assertEqual(row['gained'],row['lost'])
            self.assertEqual(row['lost'],int(row['method']=='area'))
            self.assertEqual(row['new_error'],row['lost'])
