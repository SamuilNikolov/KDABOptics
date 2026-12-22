"""Check exclusive timing and frame alignment with a deterministic clock."""
import unittest
from collections import Counter
from unittest.mock import patch

import numpy as np

from .uhd_profile import Stages,report
from .batch_profile import Pair,summary


class BatchTests(unittest.TestCase):
    def test_identical_results_all_batch_sizes(self):
        rng = np.random.default_rng(901)
        pair = Pair()
        buf = np.empty((8,2,56,96),'f')
        windows = [(1.,2.,64),(80,60,324),(51.4,8,45),(-8,5,71.2)]*2
        for high in (1,6,256):
            planes = rng.integers(0,high,(2,80,96),'u1')
            for n in range(1,9):
                buf.fill(99)
                pair(buf,planes,windows[:n])
                self.assertTrue((buf[n:]==99).all())
        rows = list(summary(pair.samples))
        self.assertEqual((rows[0]['batches'],rows[0]['windows']),(24,108))
        with self.assertRaises(ValueError):
            list(summary(pair.samples[::-1]))

    def test_refuse_different_inputs(self):
        planes = np.zeros((2,80,96),'u1')
        buf = np.full((8,2,56,96),20.,'f')
        with patch('airwatch.batch_profile.fill_grouped'),self.assertRaisesRegex(ValueError,'changed'):
            Pair()(buf,planes,[(10,20,64)])


class StageTests(unittest.TestCase):
    def test_nested_and_repeated_calls(self):
        timer = Stages(iter([0,1,2,4,6,7,9,12]).__next__)
        deep = timer.timed('cnn',lambda x:x+1)
        nested = timer.timed('search',lambda x:deep(x)+2)
        top = timer.timed('other',lambda x:nested(x)+deep(x))
        self.assertEqual(top(3),10)
        elapsed,calls = timer.frames[0]
        self.assertEqual(dict(elapsed),{'other':5,'search':3,'cnn':4})
        self.assertEqual(calls['cnn'],2)
        self.assertFalse(timer.stack)

    def test_restore_after_error(self):
        timer = Stages()
        inner = timer.timed('bad',lambda:1/0)
        with self.assertRaises(ZeroDivisionError):
            timer.timed('other',inner)()
        self.assertFalse(timer.stack)
        self.assertEqual(timer.frames[0][1]['bad'],1)
        with self.assertRaisesRegex(ValueError,'outer'):
            inner()

    def test_inactive_rows_and_timing_bounds(self):
        samples = [(Counter(other=1000000),Counter(other=1)),
                   (Counter(other=1000000,net=3000000),Counter(other=1,net=2))]
        times = [dict(frame=0,compute=1.,decode=1.),dict(frame=1,compute=4.,decode=3.)]
        stats,frames = report(samples,times)
        self.assertEqual(stats[0]['stage'],'net')
        self.assertEqual(stats[0]['share_pct'],60.)
        self.assertEqual((stats[0]['calls'],stats[0]['active'],stats[0]['mean_ms']),(2,1,1.5))
        self.assertEqual(frames[0]['net_ms'],0.)
        for invalid in (times[:1],times[::-1],[times[0],dict(times[1],compute=3.)]):
            with self.assertRaises(ValueError):
                report(samples,invalid)
