"""Regression checks for exact, bounded saved-video prefetch."""
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from .recordings import prefetch_one
from .material_cadence import main as cadence
from .run import main
from .uhd_pipeline import replay,summarize


class PipelineTests(unittest.TestCase):
    def test_overlap_bound_and_early_close(self):
        read,closed = Event(),Event()
        seen = []
        def stream():
            try:
                for i in range(6):
                    seen.append(i)
                    if i==1:
                        read.set()
                    yield i
            finally:
                closed.set()
        frames = prefetch_one(stream())
        try:
            self.assertEqual(next(frames),0)
            self.assertTrue(read.wait(timeout=3))
        finally:
            frames.close()
        self.assertTrue(closed.is_set())
        self.assertEqual(seen,[0,1])

    def test_failure_and_empty(self):
        self.assertEqual(list(prefetch_one(iter(()))),[])
        def broken():
            yield None
            raise OSError('bad frame')
        frames = prefetch_one(broken())
        self.assertIsNone(next(frames))
        with self.assertRaisesRegex(OSError,'bad frame'):
            next(frames)

    def test_saved_only(self):
        with patch('sys.argv',['airwatch.run','--prefetch','--pid','1']),patch('sys.stderr'),self.assertRaises(SystemExit):
            main()
        with patch('sys.argv',['airwatch.run','--recording','folder','--prefetch']),patch('airwatch.run.run') as run:
            main()
            self.assertTrue(run.call_args.args[0].prefetch)

    def test_replay_preserves_clocks(self):
        def frames(decoder_threads):
            self.assertEqual(decoder_threads,2)
            yield from enumerate(range(5))
        rec = SimpleNamespace(frames=frames,scene=[0,.02,.06,.07,.09],crop=lambda x:x)
        engine = SimpleNamespace(step=lambda images,t:[(images[0],t)])
        for overlap in (False,True):
            results,times,elapsed = replay(rec,engine,overlap)
            self.assertEqual([r['observations'][0] for r in results],list(enumerate(rec.scene)))
            self.assertEqual(summarize(times,elapsed)['frames'],5)
        rec.scene.append(.11)
        with self.assertRaisesRegex(ValueError,'incomplete'):
            replay(rec,engine,True)

    def test_sensor_options_require_native_frames_and_pair(self):
        args = ['cadence','--check','--sweep','rank','--normalize','--outline-sampling','grid']
        for extra in ([],['--edge','1920'],['--pair','mask','head']):
            with patch('sys.argv',args+extra),patch('sys.stderr'),self.assertRaises(SystemExit):
                cadence()

    def test_throughput_vs_latency(self):
        data = [dict(decode=20.,wait=2.,compute=26.,latency=48.,interval=t) for t in (48.,26.,26.)]
        result = summarize(data,.1)
        self.assertEqual((result['fps'],result['interval_over_budget'],result['latency_ms95']),(30.,1,48.))
        with self.assertRaises(ValueError):
            summarize(data,.09)
        data[1]['wait'] = -1.
        with self.assertRaises(ValueError):
            summarize(data,.1)
