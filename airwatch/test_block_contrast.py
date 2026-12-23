import unittest

import numpy as np

from .block_contrast import N,W,decide,project,variance
from .block_controls import Fleet,packets,replay


def data():
    t = np.arange(50)*.2
    r = np.tile([0.,1.,0.],(len(t),1))
    p = np.repeat(r[None,:,:]*2000.,2,axis=0)
    p[0,20:,0] = 25.
    p[1,:,0] = 25.
    return t,r,p


class BlockTests(unittest.TestCase):
    def test_release_and_no_future_peeking(self):
        t,r,p = data()
        obs,ready,hits = decide(t,r,p)
        self.assertEqual(np.flatnonzero(ready)[0],N+1)
        self.assertEqual(np.flatnonzero(hits['robust45'][0]).tolist(),[26])
        self.assertFalse(hits['plain'][1].any())
        np.testing.assert_allclose(obs['delta'][0,26-N],[25.,0.],atol=1.e-8)
        for n in (14,15,16,24,25,26,27,28):
            early = decide(t[:n],r[:n],p[:,:n])[2]
            for k in hits:
                np.testing.assert_array_equal(early[k],hits[k][:,:n])

    def test_clock_and_weighting(self):
        d = np.array([[15.,3.],[15.,3.],[-35.,1.]])
        v = np.array([[60.,0.],[0.,0.],[80.,0.]])
        np.testing.assert_allclose(project(d,v,.25),[[0.,3.],[15.,3.],[-15.,1.]])
        dt = abs(np.subtract.outer(np.arange(N),np.arange(N)))
        actual = variance(dt[None,:,:],[(3.,.4)])
        self.assertAlmostEqual(float(actual[0]),9.*W@(.4**dt)@W)
        self.assertAlmostEqual(float(W.sum()),0.)

    def test_chunk_boundaries_and_loss(self):
        seq = list(packets(Fleet(),'DA42',0,'both'))
        a,x = replay(seq,480)
        b,y = replay(seq,21)
        self.assertEqual(a.sum(),2400)
        np.testing.assert_array_equal(a,b)
        for k in x:
            np.testing.assert_array_equal(x[k],y[k])

    def test_cadence_rejection(self):
        t,r,p = data()
        t[5] += .1
        with self.assertRaises(ValueError):
            decide(t,r,p)
