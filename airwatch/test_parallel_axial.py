import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from .axial_search import axial
from .parallel_axial import DDL, ORDERS, WORKERS, search, summary
from .rear_match import template


class ParallelTests(unittest.TestCase):
    def test_balance(self):
        for idx in range(3):
            for n in WORKERS:
                self.assertEqual(sum(order[idx] == n for order in ORDERS), 4)

    def test_equal_results(self):
        image = np.full((240, 300), 128, np.uint8)
        for x in (90, 165):
            cv2.circle(image, (x, 80), 6, 10, -1)
        cv2.circle(image, (127, 70), 9, 30, -1)
        ref = template(image, (90, 80, 165, 80))
        expected = axial(image, ref, 'full')[0]
        self.assertEqual(search(image, ref, None), expected)
        for n in (2, 3):
            with ThreadPoolExecutor(max_workers=n) as pool:
                hit = search(image, ref, pool)
                self.assertEqual(hit.coords(), expected.coords())
                self.assertAlmostEqual(hit.score, expected.score, places=5)
                self.assertIsNone(search(image[:2], ref, pool))

    def test_paired_deadlines(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript(DDL)
        for site in ('bhx', 'bbu'):
            for n, values in enumerate(((.04, .02), (.01, .06), (.03, .03)), 1):
                for i, value in enumerate(values):
                    db.execute('INSERT INTO timings VALUES (?,?,0,0,?,?,1,1,1,1,1,0)',
                               (site, i, n, value))
        a, b, c = list(summary(db))[:3]
        self.assertEqual((a['over33'], b['added33'], b['saved33'], b['over50']), (1, 1, 1, 1))
        self.assertEqual((c['added33'], c['saved33']), (0, 1))
        db.execute('DELETE FROM timings WHERE workers=2 AND frame=1')
        with self.assertRaises(ValueError):
            list(summary(db))
