"""Regression checks for exact, bounded saved-video prefetch."""
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from .recordings import prefetch_one
from .material_cadence import main as cadence
from .run import main
from .uhd_pipeline import replay,summarize,schedule,reference_digest
from .infer import Network,classify_windows
from .grouped_timing import summarize as paired_summary


class PipelineTests(unittest.TestCase):
    def test_alternating_single_variable(self):
        self.assertEqual(list(schedule(False)),[(False,False),(True,False),(True,False),(False,False)])
        self.assertEqual(list(schedule(True)),[(True,False),(True,True),(True,True),(True,False)])
        source = dict(inputs={'clip':'a'},weights={'net':'b'})
        ref = dict(**source,decoder_threads=2,opencv_threads=1,backend=['CPUExecutionProvider'],
                   observations_sha256='d')
        self.assertEqual(reference_digest(ref,source),'d')
        for changed in (dict(inputs={}),dict(weights={}),dict(decoder_threads=1),dict(backend=['OpenCV'])):
            with self.assertRaises(ValueError):
                reference_digest(dict(ref,**changed),source)

    def test_grouped_cli(self):
        args = ['airwatch.run','--pid','1','--grouped']
        with patch('sys.argv',args),patch('airwatch.run.run') as run:
            main()
            self.assertTrue(run.call_args.args[0].grouped)
        with patch('sys.argv',args+['--ring']),patch('sys.stderr'),self.assertRaises(SystemExit):
            main()

    def test_paired_frame_accounting(self):
        trials = [dict(frame=0,first='baseline',baseline_ms=40.,joint_ms=32.),
                  dict(frame=1,first='joint',baseline_ms=20.,joint_ms=22.)]
        total,a,b = list(paired_summary(trials))
        self.assertEqual((a['first'],b['first']),('single','grouped'))
        self.assertEqual((total['saved_pct'],total['grouped_faster'],total['median_difference_ms']),(10.,1,3.))
        self.assertEqual((total['single_over_budget'],total['grouped_over_budget']),(1,0))
        for bad in (trials[:1],trials[::-1],[trials[0],dict(trials[1],joint_ms=np.nan)]):
            with self.assertRaises(ValueError):
                list(paired_summary(bad))

    def test_grouped_backend_including_partial_batch(self):
        net = Network(backend='opencv')
        grouped = Network(backend='opencv',grouped=True)
        self.assertFalse(net.grouped)
        planes = np.random.default_rng(811).integers(0,256,(2,100,178),'u1')
        params = [(3.8+9*i,25.,72.45+4*i) for i in range(19)]
        for n in (1,6,8,9,19):
            before = classify_windows(net,planes,params[:n])
            after = classify_windows(grouped,planes,params[:n])
            np.testing.assert_array_equal(before,after)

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
