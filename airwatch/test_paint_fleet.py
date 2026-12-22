"""Check geometric denominators, one-to-one matching and review categories."""
import unittest
from types import SimpleNamespace

import numpy as np

from .paint_fleet import tally,verify_ticks,width_counts


def link(track,match,ref=None,visual=None,prediction=None):
    return dict(track=track,frame=0,match=match,reference=ref,visual=visual,prediction=prediction)


class FleetTests(unittest.TestCase):
    def test_misses_and_abstentions(self):
        projected = [(i,name) for i in range(2) for name in ('DA42','DA62','C172P')]
        links = [link(1,'target','DA42','DA42','DA42'),link(2,'secondary','DA62','DA42'),
                 link(3,'secondary','C172P')]
        counts,models = tally('DA42',projected,links)
        self.assertEqual((counts['target_missed'],counts['secondary_missed']),(1,2))
        self.assertEqual((counts['secondary_visual_wrong'],counts['secondary_visual_abstained']),(1,1))
        self.assertEqual((counts['secondary_prediction_wrong'],counts['secondary_prediction_abstained']),(0,2))
        self.assertEqual(counts['output_disagreements'],1)
        self.assertEqual(sum(row['projected'] for row in models),6)
        self.assertEqual(sum(row['missed'] for row in models),3)

    def test_unknown_tracks_are_separate(self):
        links = [link(i,role,None,'DA62','DA62') for i,role in enumerate(('edge','duplicate','unexplained'))]
        counts,models = tally('DA62',[(0,'DA62')],links)
        self.assertEqual(counts['secondary_visual_wrong'],0)
        self.assertEqual(counts['target_missed'],1)
        self.assertEqual(counts['unexplained_prediction_calls'],1)
        self.assertEqual(models[0]['visual_abstained'],0)

    def test_bad_links(self):
        a = link(1,'target','DA42')
        for links in ([a,a],[a,dict(a,track=2)],[dict(a,match='secondary')],[dict(a,visual='bad')],
                      [dict(a,frame=3)],[dict(a,reference=None)],[dict(a,track=None)]):
            with self.assertRaises(ValueError):
                tally('DA42',[(0,'DA42')],links)
        with self.assertRaises(ValueError):
            tally('DA42',[(0,'DA42')]*2,[a])

    def test_full_trial_clocks(self):
        rec = SimpleNamespace(scene=np.arange(540)/30,serials=list(range(540)),fps=30,
                              lenses={0:SimpleNamespace(w=1920,h=1080)})
        frames = [dict(t=t,frame=i) for i,t in enumerate(rec.scene)]
        ticks = [dict(frame=i,tick=str(t),scene_s=str(t),take=1) for i,t in enumerate(rec.scene)]
        verify_ticks(rec,frames,ticks,1)
        for data in (frames[:-1],frames[::-1],[dict(frames[0],t=np.nan),*frames[1:]]):
            with self.assertRaises(ValueError):
                verify_ticks(rec,data,ticks,1)
        with self.assertRaises(ValueError):
            verify_ticks(rec,frames,ticks,2)

    def test_width_includes_misses_and_exact_boundary(self):
        projected = {(0,'DA62'):90.,(1,'DA62'):89.99,(2,'DA62'):150.}
        observed = [link(1,'secondary','DA62','DA42')]
        a,b,c = list(width_counts('DA42',projected,observed))
        self.assertEqual((a['min_width_px'],a['missed']),(60,1))
        self.assertEqual((b['min_width_px'],b['wrong']),(90,1))
        self.assertEqual((c['max_exclusive_px'],c['missed']),(None,1))
        with self.assertRaises(ValueError):
            list(width_counts('DA42',{(0,'DA62'):np.nan},observed))
