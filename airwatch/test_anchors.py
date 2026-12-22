"""Check the mixed-resolution crop and isolate its geometric effect."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import numpy as np

from .images import detail_patch,extract
from .infer import Box,Track,refine_anchors
from .run import Analyzer
from .uhd_replay import ANCHORS,summarize


def track(i):
    tr = Track(i)
    tr.push(.2,Box(np.array([100.,80.]),np.array([98.,80.]),110.,36.,
                   np.full(5,.2),np.zeros(3)))
    return tr


class AnchorTests(unittest.TestCase):
    def test_sensor_registration(self):
        rng = np.random.default_rng(751)
        gray = rng.integers(0,255,(60,120),dtype=np.uint8)
        change = rng.integers(0,255,gray.shape,dtype=np.uint8)
        for x,y,w in ((72,35,75),(5,2,32)):
            # At unity scale the mixed patch must equal the existing extractor.
            ref = extract((gray,change),x,y,w)
            actual = detail_patch(gray,change,1,x,y,w)
            np.testing.assert_array_equal(ref,actual)
            # With flat luminance the motion gain is exactly 1/3 for both.
            large = np.zeros((180,360,3),'u1')
            mixed = detail_patch(large,change,1/3,(x+.5)*3-.5,(y+.5)*3-.5,3*w)
            np.testing.assert_array_equal(mixed,extract((large[:60,:120,0],change),x,y,w))

    def test_single_fixed_batch_and_geometry_only(self):
        sensor = np.zeros((240,360,3),'u1')
        sensor[74:86,95:105] = 255
        for mode in ('native','control'):
            net = Mock(return_value=np.zeros((8,15),'f'))
            search = SimpleNamespace(planes=np.zeros((2,80,120),'u1'),net=net,scale=1/3)
            tracks = [track(i) for i in range(6)]
            self.assertEqual(refine_anchors(search,sensor,tracks,mode),4)
            net.assert_called_once()
            self.assertEqual(np.shape(net.call_args.args[0]),(8,2,56,96))
            self.assertEqual(bool(np.any(net.call_args.args[0])),mode=='native')
            for i,tr in enumerate(tracks):
                b = tr.history[-1][1]
                np.testing.assert_array_equal(b.anchor,[100 if i<4 else 98,80])
                np.testing.assert_array_equal(b.center,[100,80])
                self.assertEqual(b.width,110)

    def test_no_vote_falls_back(self):
        frame = np.zeros((240,360,3),'u1')
        for channel,offset in [(0,20),(8,.67),(8,3)]:
            votes = np.zeros((2,15),'f')
            votes[1,channel] = offset
            search = SimpleNamespace(planes=np.zeros((2,80,120),'u1'),net=Mock(return_value=votes),scale=1/3)
            tr = track(1)
            self.assertEqual(refine_anchors(search,frame,[tr],'native'),0)
            np.testing.assert_array_equal(tr.history[-1][1].anchor,[98,80])

    def test_invalid_search(self):
        lens = SimpleNamespace(w=3840,h=2160)
        for opts in ({},{'normalize':True},{'sweep':'rank'}):
            with self.assertRaises(ValueError):
                Analyzer({0:lens},anchor_mode='native',**opts)

    def test_reject_changed_selection(self):
        series = {k:[dict(frame=0,found=True,angle=.05,candidate='DA62')] for k in ANCHORS}
        reports = {k:dict(timed_frames=1,found=1,visual_correct=0,ms50=1,ms95=2,over_30hz_budget=0)
                   for k in ANCHORS}
        series['detail'][0]['angle'] = .04
        self.assertEqual(list(summarize(series,reports,ANCHORS))[-1]['paired_deg95'],.04)
        series['detail'][0]['candidate'] = 'DA42'
        with self.assertRaisesRegex(ValueError,'selection'):
            list(summarize(series,reports,ANCHORS))
