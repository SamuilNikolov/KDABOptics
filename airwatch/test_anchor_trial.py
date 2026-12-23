import unittest

import numpy as np

from .anchor_trial import Anchors, bridge, optical, reports, ONSET
from .gap_evidence import Packet


def pkt(i,x=0.,epoch=1):
    obs = dict(track=1,eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.]) if epoch else None
    return Packet(i*.2,i*.2+.02,np.array([x,1000.,0.]),i,obs,epoch)


class AnchorTests(unittest.TestCase):
    def test_ages_do_not_cross_reacquisition(self):
        a = Anchors()
        self.assertEqual(a.push(0,pkt(0),1),(0,0))
        self.assertEqual(a.push(1,pkt(1,10.),2),(0,0))
        self.assertIsNone(a.push(2,pkt(2,epoch=None),0))
        self.assertEqual(a.push(3,pkt(3,10.),1),(0,None))
        self.assertEqual(a.push(4,pkt(4,10.,2),1),(None,None))
        self.assertEqual(a.push(5,pkt(5,5.,2),2),(5,5))

    def test_retained_frame_times_and_unseen_truth(self):
        frames = [dict(t=5.+i*.35,observations=[dict(track=1)]) for i in range(50)]
        clip = dict(actor='A',optical=frames,targets=[['A'] for f in frames])
        clip['targets'][20] = ['B']
        masked = optical(frames,'brief')
        self.assertEqual([f['t'] for f in frames],[f['t'] for f in masked])
        self.assertEqual(bridge(clip,masked,1,10,30),'verified')
        self.assertEqual(bridge(clip,frames,1,10,30),'wrong')
        clip['targets'][15] = [None]
        self.assertEqual(bridge(clip,masked,1,10,30),'unknown')
        self.assertFalse(any(f['observations'] for f in optical(frames,'cold')[:20]))

    def test_signed_horizontal_changes(self):
        times = np.array([ONSET-.2,ONSET,ONSET+.2])
        points = np.tile([500.,2000.,3.],(3,1))
        right = np.tile([1.,0.,0.],(3,1))
        state = (times,times,points,points,None,right,np.zeros_like(points),None)
        for sign in (-1,1):
            feed,delta = reports(state,'side500',sign)
            np.testing.assert_allclose(delta[:,0],[0.,500.*sign,500.*sign])
            np.testing.assert_allclose(np.asarray(feed.points['A'])-points,delta,atol=1.e-5)
