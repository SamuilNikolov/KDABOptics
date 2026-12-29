import unittest

import numpy as np

from .sky_choice import SKIES, Record, choose, descriptor, templates


class SkyChoice(unittest.TestCase):
    def test_aperture(self):
        bgr = np.zeros((90, 160, 3), 'u1')
        bgr[:22] = [51, 102, 204]
        np.testing.assert_allclose(descriptor(bgr, 'original'), [.8, .4, .2])
        bgr[22:] = 255
        np.testing.assert_allclose(descriptor(bgr, 'original'), [.8, .4, .2])
        np.testing.assert_allclose(descriptor(bgr, 'cool'), [.72, .4, .22])
        with self.assertRaises(ValueError):
            descriptor(bgr[2:], 'original')

    def test_excludes_all_colors_of_target_seed(self):
        rows = [Record(5*j+i, str(j), s, np.array([.1, .2*i, .4]))
                for i, s in enumerate(SKIES) for j in range(5)]
        bank, train = templates(rows, '3')
        self.assertEqual(len(train), 20)
        for r in rows:
            if r.seed == '3':
                self.assertNotIn(r.i, train)
                r.x[:] = np.nan
        np.testing.assert_array_equal(templates(rows, '3')[0], bank)
        with self.assertRaises(ValueError):
            templates(rows[1:], '3')
        with self.assertRaises(ValueError):
            templates(rows+[rows[0]], '3')

    def test_weights_and_gain_invariance(self):
        x = np.array([.3, .4, .6])
        bank = np.repeat(np.array([[.5, .1*i, .2] for i in range(5)])[:, None, :], 4, axis=1)
        bank[1] = x
        for w in choose(x, bank).values():
            self.assertEqual(w.argmax(), 1)
            self.assertAlmostEqual(w.sum(), 1.)
            self.assertTrue(np.all(w >= 0))
        self.assertEqual(choose(x*.47, bank)['chroma'].argmax(), 1)
        self.assertTrue(np.isfinite(choose(x*0., bank)['mixture']).all())
        with self.assertRaises(ValueError):
            choose(np.array([.1, np.nan, .5]), bank)
