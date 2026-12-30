"""Small independent checks on the training motion audit."""
import math
import sqlite3
import unittest

import numpy as np

from .training_phase import compare, DDL, summarize, TICKS


class Phase(unittest.TestCase):
    def test_wrap_and_half_open_membership(self):
        times = [599.9, 0., 15.899, 15.9, 599.89, 1199.9]
        offsets, _, _ = compare(times, 599.9, 600.)
        np.testing.assert_array_equal(offsets < 16, [True, True, True, False, False, True])
        np.testing.assert_allclose(offsets, [0., .1, 15.999, 16., 599.99, 0.], atol=1.e-9)

    def test_circular_distance_can_match_before_start(self):
        times = [-.02, 19.9, 32., 962.1, 1927.]
        _, index, gaps = compare(times, 0., 960.)
        for t, i, d in zip(TICKS, index, gaps, strict=True):
            distances = [abs(math.remainder(x-t, 960.)) for x in times]
            self.assertAlmostEqual(d, min(distances))
            self.assertAlmostEqual(d, distances[i])
        self.assertAlmostEqual(compare([959.98], 0., 960.)[2][0], 1.52)

    def test_reject_invalid_phase_and_missing_inputs(self):
        for data, start, period in (([], 0., 600.), ([1.], 0., 16.), ([np.nan], 0., 600.),
                                     ([[0.]], 0., 600.), ([1.], np.inf, 960.)):
            with self.assertRaises(ValueError):
                compare(data, start, period)

    def test_equal_passages_and_distinct_source_frames(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript(DDL)
        db.execute("INSERT INTO samples VALUES ('x',1,'a',1,12,12,0)")
        for i in range(3):
            db.execute("INSERT INTO passages VALUES (?,'a',?,600)", (i, i*10))
            db.execute('INSERT INTO configs VALUES (?,?,5)', (str(i), i))
            if i < 2:
                db.execute("INSERT INTO members VALUES (?,'x',1,?)", (i, 12-i*10))
            db.executemany("INSERT INTO nearest VALUES (?,?,?,'x',1,?)",
                           [(i, n, float(t), [.05, .1, .2][i]) for n, t in enumerate(TICKS)])
        db.execute("INSERT INTO configs VALUES ('extra',1,5)")
        overall, shared, fresh = summarize(db)
        self.assertEqual((overall['configs'], overall['recordings'], overall['ticks']), (4, 20, 393))
        self.assertEqual((shared['passages'], shared['overlapping_frames']), (2, 1))
        self.assertEqual((overall['within_50ms'], overall['within_100ms']), (131, 262))
        self.assertEqual((fresh['ticks'], fresh['within_100ms']), (131, 0))
        db.execute('DELETE FROM nearest WHERE tick=4')
        with self.assertRaises(ValueError):
            list(summarize(db))
