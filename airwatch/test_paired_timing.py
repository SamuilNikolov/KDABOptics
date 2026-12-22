"""Synthetic timing tests without model files, recordings or wall-clock assertions."""
import unittest
from unittest.mock import patch

from . import paired_timing as timing


class Recording:
    scene = [0., .1, .1, .2, .3, .4, .5]

    def frames(self, stride):
        for i in range(0, len(self.scene), stride):
            yield i, i

    def crop(self, frame):
        return frame


class Engine:
    def __init__(self, mismatch=None):
        self.seen = []
        self.mismatch = mismatch

    def step(self, images, stamp):
        self.seen.append((images[0], stamp))
        return [dict(track=1, model='DA42', score=.90 if images[0] == self.mismatch else .91)]


class TestPairedTiming(unittest.TestCase):
    @patch.object(timing, 'threads')
    def test_order_cadence_limit_and_full_parity(self, threads):
        engines = {1: Engine(), 2: Engine()}
        rows = timing.compare(Recording(), engines, block=2, limit=5, warmup=1)
        self.assertEqual([c.args[0] for c in threads.call_args_list], [1, 2, 2, 1, 1, 2])
        self.assertEqual([r['first'] for r in rows], [1, 1, 2, 2, 1])
        self.assertEqual(engines[1].seen, engines[2].seen)
        self.assertEqual(engines[1].seen, [(0, 0.), (1, .1), (3, .2), (4, .3), (5, .4)])
        self.assertTrue(all(r['exact'] for r in rows))
        self.assertEqual(timing.summarize(rows, 1)['timed_frames'], 4)

    @patch.object(timing, 'threads')
    def test_score_only_change_during_warmup_counts(self, threads):
        rows = timing.compare(Recording(), {1: Engine(), 2: Engine(0)}, warmup=1, reverse=True)
        self.assertEqual(rows[0]['first'], 2)
        self.assertEqual(timing.summarize(rows, 2)['first_mismatch'], 0)
        self.assertEqual(timing.summarize(rows, 2)['mismatches'], 1)

    def test_steady_budget(self):
        rows = [dict(frame=i, warmup=i == 0, ms1=t, exact=True, observations1=1)
                for i, t in enumerate([1000., 1., 1000 / 30, 34.])]
        report = timing.summarize(rows, 1)
        self.assertEqual(report['warmup_total_ms'], 1000.)
        self.assertEqual(report['over_30hz_budget'], 1)
        self.assertEqual(report['ms50'], 33.333)
        self.assertEqual(report['ms95'], 33.933)
        self.assertEqual(report['ms99'], 33.987)

    def test_only_development_groups(self):
        with self.assertRaises(ValueError):
            list(timing.recordings(['WX_*']))
