import unittest

import numpy as np

from . import pixel_audit as audit
from . import pixel_capture as capture
from . import pixel_fit as fit
from .pixel_tracks import select


class FakeLens:
    def __init__(self,eye):
        self.eye=np.array(eye,float)
        self.f=200.
        self.R=np.eye(3)

    def rays(self,points):
        v=np.asarray(points)-self.eye
        return v/np.linalg.norm(v,axis=-1,keepdims=True),np.ones(len(v),bool)


def detection(point,width=50):
    return dict(anchor_px=point,center_px=point,width_px=width)


class PixelTests(unittest.TestCase):
    def test_crop(self):
        raw=np.arange(8*8*3).reshape(8,8,3)
        meta=dict(edge=8,cameras=dict(cam0=dict(height=4)))
        np.testing.assert_equal(capture.aperture(raw,meta),raw[2:6])
        with self.assertRaises(ValueError):
            capture.aperture(raw[:4],meta)

    def test_stations(self):
        a,b=capture.stations()
        self.assertAlmostEqual(np.linalg.norm(a-b),250.,places=4)
        np.testing.assert_allclose(capture.stations('raised')[1]-b,[0.,0.,45.])
        np.testing.assert_allclose(capture.stations('elevated')[1]-b,[0.,0.,60.])
        self.assertEqual(capture.SHOTS['elevated'][0],capture.SHOTS['departure'][0])

    def test_no_oracle(self):
        c=dict(enu=[1.,2.,3.],projection=1,fov=7.)
        m=dict(step_hz=30,settled=True,cameras=dict(cam0=c))
        self.assertTrue(capture.validate_frame(m,c['enu'],7.))
        self.assertFalse(capture.validate_frame(m,[1.,2.,3.1],7.))
        for bad in (dict(aircraft=[]),dict(poses={}),dict(rejected=1)):
            with self.assertRaises(ValueError):
                capture.validate_frame(dict(m,**bad),c['enu'],7.)

    def test_freeze(self):
        rows=[dict(slot=s,detections=[dict(track=k)])
              for s,k in [(0,3),(4,3),(5,1),(210,1),(220,1),(300,1)]]
        self.assertEqual(select(rows),3)
        self.assertIsNone(select(rows[3:]))

    def test_correspondences(self):
        p=detection([100.,0.,0.])
        bad=detection([100.,0.,55.])
        left=(FakeLens([0,0,0]),[(i/30.,p) for i in range(5)],{})
        right=(FakeLens([0,10,0]),[],dict(samples=[
            dict(slot=0,detections=[bad,p]),
            dict(slot=1,detections=[p,p]),
            dict(slot=2,detections=[bad]),
            dict(slot=3,detections=[dict(p,width_px=10)]),
            dict(slot=6,detections=[p])]))
        self.assertEqual(audit.matched(left,right)[1],[(0.,p)])
        self.assertFalse(audit.estimate(left,right)[2].any())
        self.assertFalse(fit.synchronized(left,right,[0.])[2].any())

    def test_exact(self):
        times=np.arange(480)/30.
        path=lambda t: np.stack([1000.+30.*t+t*t,2.*t,10.-.5*t],axis=-1)
        rows=[(s,detection(p)) for s,p in zip(times,path(times))]
        left,right=[(FakeLens(eye),rows,{}) for eye in ([0,0,0],[0,250,0])]
        q=audit.pair.replay.QUERIES
        p,v,ok,_=audit.estimate(left,right)
        self.assertTrue(ok.all())
        np.testing.assert_allclose(p[0],path(q),atol=1.e-6)
        a,b,mask,spans=fit.synchronized(left,right,q,guard=True)
        np.testing.assert_allclose(a,p[0],atol=1.e-6)
        np.testing.assert_allclose(b,v[0],atol=1.e-6)
        self.assertTrue(mask.all())
        self.assertEqual(spans.shape,(len(q),len(times)))

    def test_motion_veto(self):
        t=np.arange(100)/30.
        p=np.stack((20.*t,0.*t,0.*t),axis=1)
        p[t>=1.5,0]+=350.
        self.assertTrue(fit.fit(t,p,[1.5])[2][0])
        self.assertFalse(fit.fit(t,p,[1.5],guard=True)[2][0])
        with self.assertRaises(ValueError):
            fit.fit(t[::-1],p,[1.5])

    def test_abstain_on_gap(self):
        t=np.arange(150)/30.
        t=t[abs(t-2.)>.2]
        p=np.zeros((len(t),3))
        self.assertFalse(fit.fit(t,p,[2.])[2][0])


if __name__=='__main__':
    unittest.main()
