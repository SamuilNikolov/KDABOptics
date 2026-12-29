import unittest

from .depth_groups import summarize


class DepthGroups(unittest.TestCase):
    def test_grouping_reverses_weighted_effect(self):
        a = summarize([(1, 'a', 10, 20., 10.), (1, 'a', 10, 20., 10.),
                       (2, 'b', 1, 1., 4.), (3, 'c', 0, 0., 0.)])
        self.assertEqual(a['change'], -1.)
        self.assertGreater(a['pooled_change'], 0.)
        self.assertEqual(a['omit_pass_min'], -3.)
        self.assertEqual(a['omit_pass_max'], 1.)
        self.assertEqual(a['scheduled_passages'], 3)
        self.assertEqual(a['usable_passages'], 2)

    def test_drop_seed_and_missing(self):
        a = summarize([(1, 'a', 3, 6., 3.), (2, 'a', 2, 6., 0.), (3, 'b', 1, 0., 2.)])
        self.assertEqual(a['omit_seed_min'], -2.)
        self.assertEqual(a['omit_seed_max'], 2.)
        self.assertIsNone(summarize([(1, 'x', 0, 0., 0.)])['change'])
        with self.assertRaises(ValueError):
            summarize([(1, 'a', 1, 0., 0.), (1, 'b', 0, 0., 0.)])
