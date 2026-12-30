import unittest

import numpy as np

from .projection_thresholds import grouped, qualify, report_audit, train


class ProjectionThresholds(unittest.TestCase):
    def test_seed_exclusion_and_quantile(self):
        y = np.arange(600., dtype=float).reshape(6, 100)
        labels = np.array([0, 1, 2, 3, 4, 4])
        value, ids, n = train(y, labels, 4)
        self.assertEqual(value, 396.)
        self.assertEqual(n, 400)
        self.assertEqual(ids.tolist(), [0, 1, 2, 3])
        y[4:] = 1.e6
        self.assertEqual(train(y, labels, 4)[0], value)
        with self.assertRaises(ValueError):
            train(y, labels, 6)

    def test_passage_deletion_and_missing(self):
        ids = np.array([0, 0, 1, 2])
        usable = np.array([[1, 1], [1, 1], [0, 0], [1, 0]], bool)
        warnings = np.array([[0, 0], [0, 0], [0, 0], [1, 0]], bool)
        summary = grouped(usable, warnings, ids)
        np.testing.assert_allclose(summary[0], [.5, 1./6., 1./3.])
        np.testing.assert_allclose(summary[1], [.25, .25, 1.])
        np.testing.assert_allclose(summary[-1], [.5, 0., 0.])
        self.assertTrue(np.isnan(grouped(usable & False, warnings & False, ids)[:, 2]).all())
        with self.assertRaises(ValueError):
            grouped(usable, ~warnings, ids)

    def test_persistent_tail(self):
        levels = [10, 25, 50]
        trial = [(1., .95), (1., .89), (.8, .91)]
        self.assertEqual(qualify(levels, trial, .05), 50)
        self.assertIsNone(qualify(levels, trial, .051))
        self.assertIsNone(qualify(levels, trial, np.nan))
        trial[-1] = (.66, 1.)
        self.assertIsNone(qualify(levels, trial, 0.))

    def test_audit_no_leakage_from_unused_reports(self):
        flags = np.array([3, 7, 1, 12])
        audit = np.array([[1, 1, 2, 0], [1, 1, 2, 0], [2, 0, 0, 0], [0, 0, 1, 3]])
        self.assertEqual(report_audit(flags, audit).tolist(), [False, True, False, True])
        audit[0, 0] = 0
        with self.assertRaises(ValueError):
            report_audit(flags, audit)
