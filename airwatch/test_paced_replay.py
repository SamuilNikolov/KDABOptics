"""Synthetic-clock checks for real-time replay accounting."""
import unittest
from types import SimpleNamespace

import numpy as np

from .paced_replay import lost,paced,summary,evaluate


class PacedReplayTests(unittest.TestCase):
    def stream(self,n,delay=0.,pattern='steady'):
        clock = [0.]
        def wait(seconds):
            clock[0] += seconds
        rec = SimpleNamespace(scene=np.arange(n)/30,crop=lambda frame:frame)
        calls = []
        def step(images,t):
            calls.append(t)
            wait(delay if len(calls)==1 else .001)
            return []
        video = SimpleNamespace(grab=lambda:True,retrieve=lambda:(True,None))
        return list(paced(rec,SimpleNamespace(step=step),video,pattern,lambda:clock[0],wait)),calls

    def test_skip_obsolete_after_overrun(self):
        samples,calls = self.stream(6,.08)
        self.assertEqual([r['status'] for r,_ in samples],['processed','stale']+['processed']*4)
        self.assertTrue(samples[0][0]['late'])
        self.assertAlmostEqual(calls[1],2/30)
        self.assertAlmostEqual(samples[2][0]['queue_ms'],1000*(.08-2/30))
        self.assertFalse(samples[2][0]['late'])

    def test_loss_and_timing(self):
        samples,calls = self.stream(540,pattern='burst')
        self.assertEqual(len(calls),468)
        self.assertEqual(sum(lost(i,'periodic') for i in range(540)),108)
        self.assertAlmostEqual(calls[48],60/30)
        self.assertEqual(samples[48][0]['status'],'injected')
        self.assertAlmostEqual(samples[60][0]['age_ms'],1.)
        self.assertAlmostEqual(calls[-1],539/30)

    def test_scoring_keeps_dropped_denominator(self):
        samples,_ = self.stream(5,pattern='periodic')
        for i,label in enumerate(['DA42','DA62',None]):
            samples[i][1].append(dict(track=2,visual_model=label,ray_enu=[1.,0.,0.],center_px=[1.,1.]))
        truth = dict(model='DA42',visible=np.ones(5,bool),state=np.tile([1.,0.,0.],(5,1)),
                     center=np.ones((5,2)),size=np.ones((5,2))*60.)
        rows = evaluate(samples,truth,np.zeros(3))
        d = summary(rows)
        self.assertEqual([d[k] for k in ('correct','wrong','missed','abstained','injected')],[1]*5)
        self.assertEqual(d['slots'],5)
        self.assertEqual(d['on_time_correct'],1)
        self.assertEqual(d['located'],3)
        self.assertEqual(d['angle95_deg'],0.)
        rows[0]['late'] = True
        self.assertEqual(summary(rows)['on_time_correct'],0)
