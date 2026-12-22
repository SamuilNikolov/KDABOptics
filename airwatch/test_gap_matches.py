"""Synthetic tests for the opt-in short interruption association rule."""
import unittest

import numpy as np

from .infer import Box,Tracker


def detection(t,shift=0.,width=100.,confidence=.95):
    position = np.array([200.+80*t+shift,120.-10*t])
    return Box(position,position.copy(),width,21.,np.full(5,confidence/5),np.zeros(3))


class GapTests(unittest.TestCase):
    def recent(self,bridge=True,frames=19):
        tracker = Tracker(bridge_gaps=bridge)
        for i in range(frames):
            t = (i-frames+1)/30
            tracker.step(t,[detection(t)])
        return tracker

    def test_opt_in_and_no_invented_exposures(self):
        for enabled in (False,True):
            tracker = self.recent(enabled)
            linked = tracker.step(.433,[detection(.433)])
            self.assertEqual(len(linked),int(enabled))
            if enabled:
                self.assertEqual(linked[0].ident,1)
                self.assertEqual(len(linked[0].history),20)
                self.assertEqual(linked[0].history[-2][0],0.)
                self.assertEqual(linked[0].history[-1][0],.433)
            self.assertEqual(tracker.tracks[0].ident,1 if enabled else 2)

    def test_uncertain_detections_and_missing_frames(self):
        for boxes in [[],[detection(.4,shift=16)],[detection(.4,width=128)],
                      [detection(.4,confidence=.6)],[detection(.4),detection(.4,shift=39)]]:
            tracker = self.recent()
            self.assertEqual(tracker.step(.4,boxes),[])
        self.assertEqual(self.recent(frames=6).step(.4,[detection(.4)]),[])
        self.assertEqual(self.recent().step(.46,[detection(.46)]),[])
        tracker = self.recent()
        tracker.step(.05,[])
        self.assertEqual(tracker.step(.45,[detection(.45)]),[])

    def test_reject_competing_tracks_and_irregular_motion(self):
        tracker = self.recent()
        tracker.step(.033,[detection(.033),detection(.033,shift=45)])
        self.assertEqual(tracker.step(.44,[detection(.44)]),[])
        tracker = self.recent()
        for _,box in tracker.tracks[0].history[::3]:
            box.center[1] += 20.
        self.assertEqual(tracker.step(.4,[detection(.4)]),[])

    def test_normal_rate_unchanged(self):
        for enabled in (True,False):
            tracker = self.recent(enabled)
            found = tracker.step(.03,[detection(.03,shift=18)])
            self.assertEqual(found[0].ident,1)
            self.assertEqual(len(found[0].history),20)
