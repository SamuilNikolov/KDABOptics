import unittest

import numpy as np

from .projection_motion import affected_slots, screen


def frames(n=30, spacing=2, speed=1., width=50.):
    return {i*spacing: [dict(anchor_px=[8.+speed*i, 9.], width_px=width, track=17)] for i in range(n)}


class ProjectionMotion(unittest.TestCase):
    def test_prefix_track_only(self):
        x = frames()
        x[60] = [{'track': 8}]
        x[0].append({'track': 8})
        lock, motion, prefix = screen(x)
        self.assertEqual((lock.track, len(prefix), motion.status), (17, 30, 'kept'))
        self.assertAlmostEqual(motion.seconds, 40./30.)
        self.assertAlmostEqual(motion.displacement, 20.)
        self.assertAlmostEqual(motion.residual, 0.)
        self.assertEqual(motion.minimum, 5.)
        self.assertEqual(screen(dict(reversed(list(x.items())))), (lock, motion, prefix))

    def test_stationary_short_and_tied(self):
        self.assertEqual(screen(frames(speed=0.))[1].status, 'weak')
        self.assertEqual(screen(frames(n=15, spacing=1))[1].status, 'brief')
        self.assertEqual(screen(frames(n=14))[1].status, 'short')
        self.assertEqual(screen({})[1].status, 'empty')
        tied = frames()
        for objects in tied.values():
            objects.append({'track': 1})
        self.assertEqual(screen(tied)[1].status, 'ambiguous')

    def test_scale_noise_and_inclusive_cut(self):
        self.assertEqual(screen(frames(width=200.))[1].status, 'kept')
        self.assertEqual(screen(frames(width=201.))[1].status, 'weak')
        noisy = frames()
        for slot, objects in noisy.items():
            objects[0]['anchor_px'][1] += 10. if slot % 4 else -10.
        outcome = screen(noisy)[1]
        self.assertEqual(outcome.status, 'weak')
        self.assertAlmostEqual(outcome.minimum, 30.)
        for bad in [0., np.nan]:
            with self.assertRaises(ValueError):
                screen(frames(width=bad))

    def test_distinct_flagged_exposures(self):
        slots = np.tile([60, 90, 120, 150], (3, 1))
        tags = np.array([[1, 2, 1, 3], [1, 2, 1, 3], [2, 2, 1, 3]])
        warned = np.array([True, True, False])
        mask = np.array([7, 7, 15])
        self.assertEqual(affected_slots(mask, tags, slots, warned).tolist(), [90])
        mask[0] = 15
        self.assertEqual(affected_slots(mask, tags, slots, warned).tolist(), [90, 150])
        mask[1] = 1
        with self.assertRaises(ValueError):
            affected_slots(mask, tags, slots, warned)
