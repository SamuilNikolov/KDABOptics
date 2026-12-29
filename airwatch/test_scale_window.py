import sqlite3
import unittest
from types import SimpleNamespace

from .scale_window import SPANS, select
from .scale_window_study import DDL, summarize


class ScaleWindow(unittest.TestCase):
    def test_boundaries_and_refresh(self):
        for method, step, radius in [('near1', 5, 1), ('near2', 10, 2)]:
            item = SimpleNamespace(score=.6, spacing=SPANS[4])
            self.assertEqual(select(method, 1, .03, item),
                             (tuple(range(4-radius, 5+radius)), 'local'))
            self.assertEqual(select(method, step, .04, item)[1], 'refresh')
            item.spacing = SPANS[0]
            self.assertEqual(select(method, 2, .03, item)[0], tuple(range(radius+1)))
            item.spacing = SPANS[-1]
            self.assertEqual(select(method, 2, .03, item)[0][-1], len(SPANS)-1)

    def test_gaps_and_resets(self):
        item = SimpleNamespace(score=.39, spacing=SPANS[1])
        self.assertEqual(select('near1', 1, .03, item)[1], 'fallback')
        item.score = .4
        self.assertEqual(select('near2', 1, .2, item)[1], 'fallback')
        self.assertEqual(select('near2', 1, .03, None)[1], 'fallback')
        self.assertEqual(len(select('alternate', 1, 0., None)[0]), 9)
        self.assertEqual(len(select('all', 1, 0., None)[0]), 17)
        with self.assertRaises(ValueError):
            select('near1', 2, -.1, item)

    def test_queue_and_paired_outcomes(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript(DDL)
        for method in ('all', 'alternate', 'near1', 'near2'):
            for i in range(19):
                mismatch = (method == 'near1' and i == 2)
                db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           ('clip', 0, method, i, i/20., 0, 131071, 'test', 85 if i == 0 else 25,
                            int(i != 4), .7, 25., 1, int(mismatch), int(i == 7)))
                db.execute('INSERT INTO scores VALUES (?,?,?,?,?,?,?)',
                           ('clip', 0, method, i, 1, 11 if mismatch else 10, 0.))
        results = {r['method']: r for r in summarize(db, 'clip', 0)}
        r = results['near1']
        self.assertEqual((r['over_budget'], r['fifo_late']), (1, 2))
        self.assertEqual((r['possible'], r['lost_possible'], r['damaged']), (18, 1, 1))
        self.assertEqual((r['confirmed_correct'], r['confirmed_wrong'], r['withheld']), (17, 1, 1))
        self.assertEqual(r['timely_correct'], 15)
        self.assertEqual((results['all']['changed'], results['all']['archive_changed']), (0, 1))
