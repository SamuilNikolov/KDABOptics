import unittest

import numpy as np

from .sky_transfer_study import PRESETS, select


class SkyTransfer(unittest.TestCase):
    def test_median_is_an_observation_level_choice(self):
        p = {name: np.array([[j, j, j], [2-j, 2-j, 2-j]], float)
             for j, name in enumerate(PRESETS)}
        x = select('median', 'sunset', p, None)
        np.testing.assert_allclose(x, [[2., 2., 2.], [0., 0., 0.]])
        np.testing.assert_array_equal(x, select('median', None, p, None))
        self.assertIs(select('known', 'sunset', p, None), p['sunset'])
        self.assertIs(select('backlight', 'sunset', p, None), p['backlight'])
        self.assertIs(select('pooled', None, p, x), x)
